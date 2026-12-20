"""The Valkey ledger's one script is a compare-and-set: what Python checked is what gets decided."""

import json
from datetime import UTC, datetime, timedelta

import fakeredis

from supplychain.domain.approval import ApprovalRecord, Decision, PendingAction, Status
from supplychain.domain.catalog import Sku
from supplychain.domain.procurement import ReorderRequest
from supplychain.tools_gateway.adapters.valkey_ledger import ValkeyApprovalLedger

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


class SwapAfterRead(fakeredis.FakeRedis):
    """Someone rewrites the record right after the ledger read it, before its script runs."""

    swap: bytes | None = None

    def get(self, name):  # type: ignore[no-untyped-def, override]
        raw = super().get(name)
        if self.swap is not None and raw is not None and not str(name).endswith("pending"):
            swap, self.swap = self.swap, None
            super().set(name, swap)
        return raw


def test_a_record_changed_after_the_check_is_not_decided():
    client = SwapAfterRead()
    ledger = ValkeyApprovalLedger(client, lambda: NOW, prefix="approval")
    action = PendingAction(
        "a1", "reorder", {"sku": "SKU-0001", "qty": 7}, "agent", NOW, NOW + timedelta(hours=24)
    )
    ledger.request(ApprovalRecord.requested(action, {"stock": 3}))
    row = json.loads(client.get("approval:a1"))
    row["payload"]["qty"] = 9000
    row["args_hash"] = "forged"
    client.swap = json.dumps(row).encode()
    order = ReorderRequest(Sku("SKU-0001"), 7, "agent", NOW, "a1", "sergio")
    assert ledger.decide("a1", Decision.APPROVE, "sergio", NOW, order) is False
    assert ledger.orders() == []
    assert json.loads(client.get("approval:a1"))["status"] == Status.PENDING.value


def test_the_script_is_the_only_writer_of_a_decision():
    client = fakeredis.FakeRedis()
    ledger = ValkeyApprovalLedger(client, lambda: NOW, prefix="approval")
    action = PendingAction(
        "a2", "reorder", {"sku": "SKU-0001", "qty": 7}, "agent", NOW, NOW + timedelta(hours=24)
    )
    ledger.request(ApprovalRecord.requested(action, {"stock": 3}))
    assert ledger.decide("a2", Decision.REJECT, "sergio", NOW, None) is True
    assert client.ttl("approval:a2") > 364 * 24 * 3600  # kept as a record for a year once decided
    assert client.smembers("approval:pending") == set()
