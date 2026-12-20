"""ApprovalLedger on DynamoDB: the decision and the order in one TransactWriteItems (P15, ADR 0027).

Tables (infra/terraform/state.tf): ``approvals`` (PK ``approval_id``) and ``reorder_requests`` (PK
``approval_id``: the approval id is the order's idempotency key). ``expires_at`` is the table TTL, in epoch
seconds: the action's expiry while pending, the record's retention once decided.

``decide`` checks the record in Python, then sends one transaction: an Update of the record conditioned on
it being pending, unexpired and exactly what was checked (hash and payload), and on approve a Put of the order
conditioned on no order existing for that id. DynamoDB applies both or neither."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator, Sequence
from datetime import datetime
from typing import Any

from supplychain.domain.approval import RECORD_RETENTION, ApprovalRecord, Decision, PendingAction, Status
from supplychain.domain.catalog import Sku
from supplychain.domain.procurement import ReorderRequest

CONFLICT_RETRIES = 3  # a TransactionConflict is another transaction on the same item, not a failed condition
STATUS = {Decision.APPROVE: Status.APPROVED, Decision.REJECT: Status.REJECTED}
Item = dict[str, dict[str, str]]


class DynamoApprovalLedger:
    def __init__(
        self,
        client: Any,  # a boto3 DynamoDB client: boto3 ships no types the strict check can use
        clock: Callable[[], datetime],
        approvals_table: str = "approvals",
        orders_table: str = "reorder_requests",
    ) -> None:
        self._client = client
        self._clock = clock
        self._approvals = approvals_table
        self._orders = orders_table

    def request(self, record: ApprovalRecord) -> None:
        self._client.put_item(TableName=self._approvals, Item=_item(record))

    def get(self, approval_id: str) -> ApprovalRecord | None:
        found = self._client.get_item(
            TableName=self._approvals, Key={"approval_id": {"S": approval_id}}, ConsistentRead=True
        ).get("Item")
        return None if found is None else self._visible(_record(found))

    def pending(self) -> Sequence[ApprovalRecord]:
        # A Scan is fine for a queue of a few dozen; production adds a GSI on status (ADR 0027).
        rows = self._scan(
            self._approvals,
            FilterExpression="#s = :pending",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":pending": {"S": Status.PENDING.value}},
        )
        live = [r for r in (self._visible(_record(i)) for i in rows) if r is not None]
        return sorted(live, key=lambda r: r.action.created_at)

    def decide(
        self, approval_id: str, decision: Decision, by: str, at: datetime, order: ReorderRequest | None
    ) -> bool:
        now = self._clock()
        found = self._client.get_item(
            TableName=self._approvals, Key={"approval_id": {"S": approval_id}}, ConsistentRead=True
        ).get("Item")
        if found is None:
            return False
        r = _record(found)
        if r.status is not Status.PENDING or r.action.expired(now) or not r.intact():
            return False
        update = {
            "Update": {
                "TableName": self._approvals,
                "Key": {"approval_id": {"S": approval_id}},
                "UpdateExpression": (
                    "SET #s = :decision, decided_by = :by, decided_at = :at, executed_at = :ex,"
                    " expires_at = :ttl"
                ),
                "ConditionExpression": (
                    "#s = :pending AND action_expires_at > :now AND args_hash = :hash AND payload = :payload"
                ),
                "ExpressionAttributeNames": {"#s": "status"},
                "ExpressionAttributeValues": {
                    ":decision": {"S": STATUS[decision].value},
                    ":by": {"S": by},
                    ":at": {"S": at.isoformat()},
                    ":ex": {"S": at.isoformat() if order is not None else ""},
                    ":ttl": {"N": str(int((at + RECORD_RETENTION).timestamp()))},
                    ":pending": {"S": Status.PENDING.value},
                    ":now": {"N": str(now.timestamp())},
                    ":hash": {"S": r.args_hash},
                    ":payload": found["payload"],
                },
            }
        }
        writes: list[dict[str, Any]] = [update]
        if order is not None:
            writes.append(
                {
                    "Put": {
                        "TableName": self._orders,
                        "Item": _order_item(order),
                        "ConditionExpression": "attribute_not_exists(approval_id)",
                    }
                }
            )
        for attempt in range(CONFLICT_RETRIES + 1):
            try:
                self._client.transact_write_items(TransactItems=writes)
                return True
            except self._client.exceptions.TransactionCanceledException as e:
                if not _conflict(e):
                    return False  # a condition failed: decided, expired or changed; the caller re-reads
                if attempt == CONFLICT_RETRIES:
                    raise  # still racing another transaction: an error, never "already decided"
                time.sleep(0.05 * 2**attempt)
        return False  # not reached: the last attempt returns or raises

    def orders(self) -> Sequence[ReorderRequest]:
        return sorted((_order(i) for i in self._scan(self._orders)), key=lambda o: o.created_at)

    def _visible(self, r: ApprovalRecord) -> ApprovalRecord | None:
        now = self._clock()
        if r.status is Status.PENDING:
            return None if r.action.expired(now) else r
        if r.decided_at is None:
            return None
        return r if now < r.decided_at + RECORD_RETENTION else None

    def _scan(self, table: str, **kwargs: Any) -> Iterator[Item]:
        page: dict[str, Any] = self._client.scan(TableName=table, ConsistentRead=True, **kwargs)
        yield from page.get("Items", [])
        while "LastEvaluatedKey" in page:
            page = self._client.scan(
                TableName=table, ConsistentRead=True, ExclusiveStartKey=page["LastEvaluatedKey"], **kwargs
            )
            yield from page.get("Items", [])


def create_tables(
    client: Any, approvals_table: str = "approvals", orders_table: str = "reorder_requests"
) -> None:
    """For tests and local runs; on AWS the tables come from Terraform (state.tf)."""
    for table in (approvals_table, orders_table):
        client.create_table(
            TableName=table,
            KeySchema=[{"AttributeName": "approval_id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "approval_id", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )


def _s(v: str) -> dict[str, str]:
    return {"S": v}


def _item(r: ApprovalRecord) -> Item:
    a = r.action
    return {
        "approval_id": _s(a.id),
        "kind": _s(a.kind),
        "payload": _s(json.dumps(dict(a.payload), sort_keys=True)),
        "requested_by": _s(a.requested_by),
        "created_at": _s(a.created_at.isoformat()),
        "action_expires_at": {"N": str(a.expires_at.timestamp())},
        "action_expires_iso": _s(a.expires_at.isoformat()),
        "expires_at": {"N": str(int(a.expires_at.timestamp()))},
        "args_hash": _s(r.args_hash),
        "evidence": _s(json.dumps(dict(r.evidence), sort_keys=True)),
        "status": _s(r.status.value),
        "decided_by": _s(r.decided_by),
        "decided_at": _s(r.decided_at.isoformat() if r.decided_at else ""),
        "executed_at": _s(r.executed_at.isoformat() if r.executed_at else ""),
    }


def _time(v: str) -> datetime | None:
    return datetime.fromisoformat(v) if v else None


def _record(i: Item) -> ApprovalRecord:
    action = PendingAction(
        i["approval_id"]["S"],
        i["kind"]["S"],
        json.loads(i["payload"]["S"]),
        i["requested_by"]["S"],
        datetime.fromisoformat(i["created_at"]["S"]),
        datetime.fromisoformat(i["action_expires_iso"]["S"]),
    )
    return ApprovalRecord(
        action,
        i["args_hash"]["S"],
        json.loads(i["evidence"]["S"]),
        Status(i["status"]["S"]),
        i["decided_by"]["S"],
        _time(i["decided_at"]["S"]),
        _time(i["executed_at"]["S"]),
    )


def _order_item(o: ReorderRequest) -> Item:
    return {
        "approval_id": _s(o.approval_id),
        "sku": _s(o.sku.value),
        "qty": {"N": str(o.qty)},
        "requested_by": _s(o.requested_by),
        "created_at": _s(o.created_at.isoformat()),
        "approved_by": _s(o.approved_by),
    }


def _order(i: Item) -> ReorderRequest:
    return ReorderRequest(
        Sku(i["sku"]["S"]),
        int(i["qty"]["N"]),
        i["requested_by"]["S"],
        datetime.fromisoformat(i["created_at"]["S"]),
        i["approval_id"]["S"],
        i["approved_by"]["S"],
    )


def _conflict(error: Any) -> bool:
    """True when DynamoDB cancelled the transaction for a concurrent one, not for a condition that failed."""
    reasons = error.response.get("CancellationReasons", [])
    codes = {r.get("Code") for r in reasons}
    return "TransactionConflict" in codes and "ConditionalCheckFailed" not in codes
