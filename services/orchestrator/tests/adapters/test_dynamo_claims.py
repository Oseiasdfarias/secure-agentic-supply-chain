"""DynamoDB only: a write fenced by a claim's token goes in only while that claim is current (P16)."""

from datetime import UTC, datetime, timedelta

import boto3
import pytest
from moto import mock_aws

LEASE = timedelta(seconds=120)


@pytest.fixture
def world():
    from supplychain.orchestrator.adapters.dynamo_claims import DynamoTaskClaims, create_table

    with mock_aws():
        client = boto3.client("dynamodb", region_name="us-east-1")
        create_table(client)
        client.create_table(
            TableName="results",
            KeySchema=[{"AttributeName": "job_id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "job_id", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        now = {"t": datetime(2026, 12, 20, 12, 0, tzinfo=UTC)}
        yield DynamoTaskClaims(client, lambda: now["t"]), client, now


def test_put_fenced_refuses_a_stale_token(world):
    claims, client, now = world
    a = claims.claim("session:s1", "worker-a", LEASE)
    now["t"] += LEASE + timedelta(seconds=1)
    b = claims.claim("session:s1", "worker-b", LEASE)
    item = {"job_id": {"S": "j1"}, "text": {"S": "from a"}}
    assert claims.put_fenced(a, "results", item) is False
    assert "Item" not in client.get_item(TableName="results", Key={"job_id": {"S": "j1"}})
    item = {"job_id": {"S": "j1"}, "text": {"S": "from b"}}
    assert claims.put_fenced(b, "results", item) is True
    stored = client.get_item(TableName="results", Key={"job_id": {"S": "j1"}})["Item"]
    assert stored["text"]["S"] == "from b"
