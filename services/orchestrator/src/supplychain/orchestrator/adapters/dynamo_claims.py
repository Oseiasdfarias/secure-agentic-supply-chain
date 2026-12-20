"""TaskClaims on DynamoDB: conditional writes on one item per resource (P16, ADR 0028).

Table ``task_claims`` (infra/terraform/state.tf), PK ``resource``; ``owner``, ``token``, ``expires_at`` (epoch
ms), ``done`` (JSON). The item has no TTL on purpose: the token must outlive every lease.

``put_fenced`` is what makes a token useful outside this table: one TransactWriteItems with a ConditionCheck
that the claim is still current and the Put of the caller's item. A worker that lost its lease writes
nothing."""

from __future__ import annotations

import contextlib
import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from supplychain.orchestrator.application.claims import Claim

NAMES = {"#r": "resource", "#o": "owner", "#t": "token", "#e": "expires_at"}
CURRENT = "#o = :owner AND #t = :token AND #e > :now"


class DynamoTaskClaims:
    def __init__(
        self,
        client: Any,  # a boto3 DynamoDB client: boto3 ships no types the strict check can use
        clock: Callable[[], datetime],
        table: str = "task_claims",
    ) -> None:
        self._client = client
        self._clock = clock
        self._table = table
        self._failed = client.exceptions.ConditionalCheckFailedException

    def claim(self, resource: str, owner: str, lease: timedelta) -> Claim | None:
        now = self._clock()
        expires = _ms(now + lease)
        values = {":owner": {"S": owner}, ":exp": {"N": str(expires)}}
        try:  # the same owner again (renewing, or back after a lapse no one used): the token stays
            row = self._update(
                resource, "SET #e = :exp", "#o = :owner", values, names={"#o": "owner", "#e": "expires_at"}
            )
        except self._failed:
            try:  # a new owner: free, released or lapsed; the token rises by one
                row = self._update(
                    resource,
                    "SET #o = :owner, #e = :exp, #t = if_not_exists(#t, :zero) + :one",
                    "attribute_not_exists(#r) OR #o = :empty OR #e <= :now",
                    {
                        **values,
                        ":now": {"N": str(_ms(now))},
                        ":zero": {"N": "0"},
                        ":one": {"N": "1"},
                        ":empty": {"S": ""},
                    },
                    names=NAMES,
                )
            except self._failed:
                return None
        return Claim(resource, owner, int(row["token"]["N"]), _at(expires))

    def renew(self, claim: Claim, lease: timedelta) -> Claim | None:
        now = self._clock()
        expires = _ms(now + lease)
        try:
            self._update(
                claim.resource,
                "SET #e = :exp",
                CURRENT,
                {**self._fence(claim, now), ":exp": {"N": str(expires)}},
            )
        except self._failed:
            return None
        return Claim(claim.resource, claim.owner, claim.token, _at(expires))

    def release(self, claim: Claim) -> None:
        fence = self._fence(claim, self._clock())
        del fence[":now"]
        with contextlib.suppress(self._failed):  # a stranger's release changes nothing
            self._update(
                claim.resource,
                "SET #o = :empty, #e = :zero",
                "#o = :owner AND #t = :token",
                {**fence, ":empty": {"S": ""}, ":zero": {"N": "0"}},
                names={"#o": "owner", "#t": "token", "#e": "expires_at"},
            )

    def holds(self, claim: Claim) -> bool:
        row = self._get(claim.resource)
        return (
            row is not None
            and row.get("owner", {}).get("S") == claim.owner
            and row.get("token", {}).get("N") == str(claim.token)
            and int(row.get("expires_at", {}).get("N", "0")) > _ms(self._clock())
        )

    def done(self, claim: Claim, evidence: Mapping[str, str]) -> bool:
        now = self._clock()
        record = {**evidence, "done_at": now.isoformat(), "owner": claim.owner, "token": str(claim.token)}
        try:
            self._update(
                claim.resource,
                "SET #d = :done",
                CURRENT,
                {**self._fence(claim, now), ":done": {"S": json.dumps(record, sort_keys=True)}},
                names={**_current_names(), "#d": "done"},
            )
        except self._failed:
            return False
        return True

    def last_done(self, resource: str) -> Mapping[str, str] | None:
        row = self._get(resource)
        raw = (row or {}).get("done", {}).get("S")
        if not raw:
            return None
        done: dict[str, str] = json.loads(raw)
        return done

    def put_fenced(self, claim: Claim, table: str, item: Mapping[str, Any]) -> bool:
        """Put ``item`` into ``table`` only while ``claim`` is current, in one transaction."""
        check = {
            "ConditionCheck": {
                "TableName": self._table,
                "Key": {"resource": {"S": claim.resource}},
                "ConditionExpression": CURRENT,
                "ExpressionAttributeNames": _current_names(),
                "ExpressionAttributeValues": self._fence(claim, self._clock()),
            }
        }
        try:
            self._client.transact_write_items(
                TransactItems=[check, {"Put": {"TableName": table, "Item": dict(item)}}]
            )
        except self._client.exceptions.TransactionCanceledException:
            return False
        return True

    def _update(
        self,
        resource: str,
        expression: str,
        condition: str,
        values: dict[str, Any],
        names: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        out: dict[str, Any] = self._client.update_item(
            TableName=self._table,
            Key={"resource": {"S": resource}},
            UpdateExpression=expression,
            ConditionExpression=condition,
            ExpressionAttributeNames=names or _current_names(),
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )
        attributes: dict[str, Any] = out["Attributes"]
        return attributes

    def _get(self, resource: str) -> dict[str, Any] | None:
        found: dict[str, Any] | None = self._client.get_item(
            TableName=self._table, Key={"resource": {"S": resource}}, ConsistentRead=True
        ).get("Item")
        return found

    @staticmethod
    def _fence(claim: Claim, now: datetime) -> dict[str, Any]:
        return {
            ":owner": {"S": claim.owner},
            ":token": {"N": str(claim.token)},
            ":now": {"N": str(_ms(now))},
        }


def create_table(client: Any, table: str = "task_claims") -> None:
    """For tests and local runs; on AWS the table comes from Terraform (state.tf)."""
    client.create_table(
        TableName=table,
        KeySchema=[{"AttributeName": "resource", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "resource", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )


def _current_names() -> dict[str, str]:
    return {"#o": "owner", "#t": "token", "#e": "expires_at"}


def _ms(t: datetime) -> int:
    return int(t.timestamp() * 1000)


def _at(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)
