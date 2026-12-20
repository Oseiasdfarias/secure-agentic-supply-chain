"""Review finding (P15): a transient TransactionConflict is retried, never reported as "already decided"."""

from datetime import UTC, datetime, timedelta

import boto3
import pytest
from moto import mock_aws

from supplychain.domain.approval import ApprovalRecord, Decision, PendingAction
from supplychain.tools_gateway.adapters import dynamo_ledger
from supplychain.tools_gateway.adapters.dynamo_ledger import DynamoApprovalLedger, create_tables

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


class Conflicting:
    """Cancels the first ``times`` transactions the way DynamoDB does when another one holds the item."""

    def __init__(self, client, times: int, code: str = "TransactionConflict") -> None:
        self._client, self.left, self._code = client, times, code
        self.calls = 0

    def transact_write_items(self, **kwargs):
        self.calls += 1
        if self.left > 0:
            self.left -= 1
            raise self._client.exceptions.TransactionCanceledException(
                {
                    "Error": {"Code": "TransactionCanceledException", "Message": "cancelled"},
                    "CancellationReasons": [{"Code": self._code}],
                },
                "TransactWriteItems",
            )
        return self._client.transact_write_items(**kwargs)

    def __getattr__(self, name: str):
        return getattr(self._client, name)


@pytest.fixture
def aws(monkeypatch):
    monkeypatch.setattr(dynamo_ledger.time, "sleep", lambda _: None)
    with mock_aws():
        client = boto3.client("dynamodb", region_name="us-east-1")
        create_tables(client)
        yield client


def pending(ledger: DynamoApprovalLedger) -> str:
    action = PendingAction(
        "a1", "reorder", {"sku": "SKU-0001", "qty": 7}, "supervisor-client", NOW, NOW + timedelta(hours=24)
    )
    ledger.request(
        ApprovalRecord.requested(action, {"stock": 3, "reorder_point": 10, "supplier_id": "SUP-1"})
    )
    return action.id


def test_a_conflict_is_retried_and_the_decision_lands(aws):
    client = Conflicting(aws, times=2)
    ledger = DynamoApprovalLedger(client, lambda: NOW)
    approval_id = pending(ledger)
    assert ledger.decide(approval_id, Decision.REJECT, "sergio.supervisor", NOW, None) is True
    assert client.calls == 3


def test_a_conflict_that_does_not_clear_is_an_error_not_already_decided(aws):
    client = Conflicting(aws, times=10)
    ledger = DynamoApprovalLedger(client, lambda: NOW)
    approval_id = pending(ledger)
    with pytest.raises(aws.exceptions.TransactionCanceledException):
        ledger.decide(approval_id, Decision.REJECT, "sergio.supervisor", NOW, None)
    assert client.calls == dynamo_ledger.CONFLICT_RETRIES + 1


def test_a_failed_condition_is_not_retried(aws):
    client = Conflicting(aws, times=1, code="ConditionalCheckFailed")
    ledger = DynamoApprovalLedger(client, lambda: NOW)
    approval_id = pending(ledger)
    assert ledger.decide(approval_id, Decision.REJECT, "sergio.supervisor", NOW, None) is False
    assert client.calls == 1
