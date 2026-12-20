from datetime import UTC, datetime, timedelta

from supplychain.domain.approval import ApprovalRecord, PendingAction, Status, args_hash

NOW = datetime(2026, 12, 20, 12, tzinfo=UTC)


def _action(qty: int = 5) -> PendingAction:
    return PendingAction(
        "a1", "reorder", {"sku": "SKU-0001", "qty": qty}, "supervisor-client", NOW, NOW + timedelta(hours=24)
    )


def test_args_hash_ignores_key_order():
    assert args_hash("reorder", {"sku": "SKU-0001", "qty": 5}) == args_hash(
        "reorder", {"qty": 5, "sku": "SKU-0001"}
    )


def test_args_hash_changes_with_any_argument():
    base = args_hash("reorder", {"sku": "SKU-0001", "qty": 5})
    assert args_hash("reorder", {"sku": "SKU-0001", "qty": 6}) != base
    assert args_hash("cancel", {"sku": "SKU-0001", "qty": 5}) != base


def test_requested_record_is_pending_and_intact():
    record = ApprovalRecord.requested(_action(), {"on_hand": 3})
    assert record.status is Status.PENDING
    assert record.intact()
    assert record.evidence == {"on_hand": 3}


def test_tampered_payload_is_not_intact():
    record = ApprovalRecord.requested(_action(5), {})
    tampered = ApprovalRecord(_action(500), record.args_hash, record.evidence, record.status)
    assert not tampered.intact()
