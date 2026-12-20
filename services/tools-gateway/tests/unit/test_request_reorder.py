import threading
from datetime import UTC, datetime, timedelta

import pytest
from gateway_fakes import ITEMS, InMemoryInventoryRepository

from supplychain.domain.approval import Decision, Status
from supplychain.tools_gateway.adapters.memory import InMemoryApprovalLedger
from supplychain.tools_gateway.application.errors import (
    AlreadyDecidedError,
    InvalidInputError,
    NotFoundError,
)
from supplychain.tools_gateway.application.use_cases import DecideAction, ListPending, RequestReorder

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


def make():
    clock = Clock()
    ledger = InMemoryApprovalLedger(clock)
    request = RequestReorder(InMemoryInventoryRepository(ITEMS), ledger, clock=clock)
    return request, DecideAction(ledger, clock), ListPending(ledger), Orders(ledger), clock


class Orders:
    """The orders a ledger holds, read like the old log: ``all()``."""

    def __init__(self, ledger: InMemoryApprovalLedger) -> None:
        self._ledger = ledger

    def all(self):  # type: ignore[no-untyped-def]
        return list(self._ledger.orders())


def test_a_request_creates_a_pending_action_and_writes_nothing():
    request, _, pending, log, _ = make()
    view = request("sku-0001", 50, requested_by="supervisor-client").to_dict()
    assert view["status"] == "pending_approval"
    assert view["sku"] == "SKU-0001"
    assert view["qty"] == 50
    assert view["requested_by"] == "supervisor-client"
    assert view["expires_at"] == "2026-11-30T12:00:00+00:00"  # 24 h
    assert len(view["approval_id"]) >= 16
    assert log.all() == []
    assert [p.approval_id for p in pending()] == [view["approval_id"]]


def test_approval_writes_once_with_both_identities():
    request, decide, pending, log, _ = make()
    approval_id = request("SKU-0001", 50, requested_by="supervisor-client").approval_id
    view = decide(approval_id, Decision.APPROVE, decided_by="supervisor-client")
    assert view.decision == "approve"
    [written] = log.all()
    assert (written.sku.value, written.qty, written.requested_by) == ("SKU-0001", 50, "supervisor-client")
    assert (written.approval_id, written.approved_by) == (approval_id, "supervisor-client")
    assert pending() == []


def test_rejection_writes_nothing():
    request, decide, pending, log, _ = make()
    approval_id = request("SKU-0001", 50, requested_by="supervisor-client").approval_id
    assert decide(approval_id, Decision.REJECT, decided_by="supervisor-client").decision == "reject"
    assert log.all() == []
    assert pending() == []


def test_a_decided_action_cannot_be_decided_again():
    request, decide, _, log, _ = make()
    approval_id = request("SKU-0001", 50, requested_by="supervisor-client").approval_id
    decide(approval_id, Decision.APPROVE, decided_by="supervisor-client")
    for decision in Decision:
        with pytest.raises(AlreadyDecidedError):
            decide(approval_id, decision, decided_by="supervisor-client")
    assert len(log.all()) == 1


def test_an_expired_action_is_gone():
    request, decide, pending, log, clock = make()
    approval_id = request("SKU-0001", 50, requested_by="supervisor-client").approval_id
    clock.now = NOW + timedelta(hours=24, seconds=1)
    assert pending() == []
    with pytest.raises(NotFoundError):
        decide(approval_id, Decision.APPROVE, decided_by="supervisor-client")
    assert log.all() == []


def test_unknown_id():
    _, decide, _, log, _ = make()
    with pytest.raises(NotFoundError):
        decide("nope", Decision.APPROVE, decided_by="supervisor-client")
    assert log.all() == []


def test_concurrent_approvals_write_once():
    request, decide, _, log, _ = make()
    approval_id = request("SKU-0001", 50, requested_by="supervisor-client").approval_id
    barrier = threading.Barrier(8)
    outcomes: list[str] = []

    def approve() -> None:
        barrier.wait()
        try:
            decide(approval_id, Decision.APPROVE, decided_by="supervisor-client")
            outcomes.append("ok")
        except AlreadyDecidedError:
            outcomes.append("conflict")

    threads = [threading.Thread(target=approve) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["conflict"] * 7 + ["ok"]
    assert len(log.all()) == 1


@pytest.mark.parametrize("qty", [0, -3, 10_001])
def test_quantity_bounds(qty):
    request, _, pending, _, _ = make()
    with pytest.raises(InvalidInputError, match="quantity"):
        request("SKU-0001", qty, requested_by="supervisor-client")
    assert pending() == []


def test_unknown_sku():
    request, _, pending, _, _ = make()
    with pytest.raises(NotFoundError):
        request("SKU-9999", 5, requested_by="supervisor-client")
    assert pending() == []


# P12: idempotency key ------------------------------------------------------------------------------------
def make_idempotent():
    from supplychain.security.idempotency import InMemoryIdempotencyStore

    clock = Clock()
    actions = InMemoryApprovalLedger(clock)
    request = RequestReorder(
        InMemoryInventoryRepository(ITEMS), actions, clock=clock, idempotency=InMemoryIdempotencyStore()
    )
    return request, ListPending(actions)


def test_a_repeated_request_key_returns_the_same_pending_action():
    request, pending = make_idempotent()
    first = request("SKU-0001", 50, requested_by="supervisor-client", request_key="msg-1")
    again = request("SKU-0001", 50, requested_by="supervisor-client", request_key="msg-1")
    assert again.approval_id == first.approval_id
    assert (first.replayed, again.replayed) == (False, True)
    assert len(pending()) == 1


def test_the_key_covers_the_arguments_and_the_caller():
    request, pending = make_idempotent()
    request("SKU-0001", 50, requested_by="supervisor-client", request_key="msg-1")
    request("SKU-0001", 60, requested_by="supervisor-client", request_key="msg-1")  # another write
    request("SKU-0001", 50, requested_by="other-client", request_key="msg-1")  # another caller
    assert len(pending()) == 3


def test_without_a_key_nothing_is_deduplicated():
    request, pending = make_idempotent()
    request("SKU-0001", 50, requested_by="supervisor-client")
    request("SKU-0001", 50, requested_by="supervisor-client")
    assert len(pending()) == 2


def test_concurrent_redeliveries_create_one_pending_action():
    request, pending = make_idempotent()
    barrier = threading.Barrier(6)
    ids: list[str] = []

    def go() -> None:
        barrier.wait()
        ids.append(request("SKU-0001", 50, requested_by="supervisor-client", request_key="msg-9").approval_id)

    threads = [threading.Thread(target=go) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(set(ids)) == 1
    assert len(pending()) == 1


def test_a_replay_after_the_action_expired_creates_a_new_one():
    """The idempotency key outlives the 24 h action: a late retry must not get back an approval now gone."""
    from supplychain.security.idempotency import InMemoryIdempotencyStore

    clock = Clock()
    actions = InMemoryApprovalLedger(clock)
    request = RequestReorder(
        InMemoryInventoryRepository(ITEMS), actions, clock=clock, idempotency=InMemoryIdempotencyStore()
    )
    first = request("SKU-0001", 50, requested_by="supervisor-client", request_key="msg-1")
    clock.now += timedelta(hours=30)
    again = request("SKU-0001", 50, requested_by="supervisor-client", request_key="msg-1")
    assert again.approval_id != first.approval_id
    assert again.replayed is False
    assert [p.approval_id for p in ListPending(actions)()] == [again.approval_id]
    assert request("SKU-0001", 50, requested_by="supervisor-client", request_key="msg-1").replayed


class FlakyLedger(InMemoryApprovalLedger):
    """The order write fails once, inside the atomic step: nothing of the decision may stay behind."""

    def __init__(self, clock) -> None:  # type: ignore[no-untyped-def]
        super().__init__(clock)
        self.fail = True

    def _store_order(self, order):  # type: ignore[no-untyped-def]
        if self.fail:
            self.fail = False
            raise RuntimeError("store down")
        super()._store_order(order)


def test_failed_order_write_leaves_it_pending():
    clock = Clock()
    ledger = FlakyLedger(clock)
    request = RequestReorder(InMemoryInventoryRepository(ITEMS), ledger, clock=clock)
    decide = DecideAction(ledger, clock)
    approval_id = request("SKU-0001", 50, requested_by="supervisor-client").approval_id
    with pytest.raises(RuntimeError):
        decide(approval_id, Decision.APPROVE, decided_by="sergio")
    assert ledger.get(approval_id).status is Status.PENDING  # still waiting for a human
    assert [p.approval_id for p in ListPending(ledger)()] == [approval_id]
    decide(approval_id, Decision.APPROVE, decided_by="sergio")
    assert len(ledger.orders()) == 1


def test_pending_view_shows_the_evidence_from_inventory():
    request, _, pending, _, _ = make()
    item = next(i for i in ITEMS if i.sku.value == "SKU-0001")
    request("SKU-0001", 50, requested_by="supervisor-client")
    [view] = pending()
    assert view.to_dict()["evidence"] == {
        "stock": item.stock,
        "reorder_point": item.reorder_point,
        "supplier_id": item.supplier_id,
    }


def test_a_tampered_record_is_refused_with_an_integrity_error():
    import dataclasses

    from supplychain.tools_gateway.application.errors import IntegrityError

    request, decide, _, log, _ = make()
    ledger = decide._ledger
    approval_id = request("SKU-0001", 50, requested_by="supervisor-client").approval_id
    r = ledger._records[approval_id]
    ledger._records[approval_id] = dataclasses.replace(
        r, action=dataclasses.replace(r.action, payload={"sku": "SKU-0001", "qty": 5000})
    )
    with pytest.raises(IntegrityError, match="approved arguments changed"):
        decide(approval_id, Decision.APPROVE, decided_by="sergio")
    assert log.all() == []


@pytest.mark.parametrize(
    ("decision", "word"), [(Decision.APPROVE, "approved"), (Decision.REJECT, "rejected")]
)
def test_the_audit_line_names_the_decision(caplog, decision, word):
    request, decide, _, _, _ = make()
    approval_id = request("SKU-0001", 50, requested_by="supervisor-client").approval_id
    with caplog.at_level("INFO", logger="supplychain.audit"):
        decide(approval_id, decision, decided_by="sergio")
    assert f"approval {approval_id} {word} by sergio" in caplog.text


# P15: a later run reads the decision ----------------------------------------------------------------------
def test_status_of_my_approved_reorder():
    from supplychain.tools_gateway.application.use_cases import GetApprovalStatus

    request, decide, _, _, _ = make()
    ledger = decide._ledger
    approval_id = request("SKU-0001", 50, requested_by="supervisor-client").approval_id
    decide(approval_id, Decision.APPROVE, decided_by="sergio.supervisor")
    view = GetApprovalStatus(ledger)(approval_id, requested_by="supervisor-client").to_dict()
    assert view["status"] == "approved"
    assert view["executed"] is True
    assert view["args_hash"] == ledger.get(approval_id).args_hash
    assert (view["kind"], view["sku"], view["qty"]) == ("reorder", "SKU-0001", 50)
    assert view["decided_by"] == "sergio.supervisor"
    assert view["decided_at"] == NOW.isoformat()


def test_status_of_a_pending_request():
    from supplychain.tools_gateway.application.use_cases import GetApprovalStatus

    request, decide, _, _, _ = make()
    approval_id = request("SKU-0001", 50, requested_by="supervisor-client").approval_id
    view = GetApprovalStatus(decide._ledger)(approval_id, requested_by="supervisor-client").to_dict()
    assert (view["status"], view["executed"], view["decided_by"], view["decided_at"]) == (
        "pending",
        False,
        "",
        "",
    )


def test_status_of_someone_elses_approval_looks_unknown():
    from supplychain.tools_gateway.application.use_cases import GetApprovalStatus

    request, decide, _, _, _ = make()
    status = GetApprovalStatus(decide._ledger)
    approval_id = request("SKU-0001", 50, requested_by="supervisor-client").approval_id
    with pytest.raises(NotFoundError) as other:
        status(approval_id, requested_by="other-client")
    with pytest.raises(NotFoundError) as unknown:
        status("nope", requested_by="other-client")
    assert str(other.value) == str(unknown.value) == "approval not found"
