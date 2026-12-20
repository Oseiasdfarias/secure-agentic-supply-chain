"""ValkeyResults.put with a fence: one Lua script checks the claim and stores the result (P16)."""

from datetime import UTC, datetime, timedelta

import fakeredis

from supplychain.orchestrator.adapters.valkey_claims import ValkeyTaskClaims
from supplychain.orchestrator.adapters.valkey_queue import ValkeyResults

LEASE = timedelta(seconds=120)


def test_a_stale_claim_cannot_store_a_result():
    now = {"t": datetime(2026, 12, 20, 12, 0, tzinfo=UTC)}
    client = fakeredis.FakeRedis()
    claims = ValkeyTaskClaims(client, lambda: now["t"])
    results = ValkeyResults(client, clock=lambda: now["t"])
    a = claims.claim("session:s1", "worker-a", LEASE)
    assert results.put("j1", {"result": "a, on time"}, fence=a) is True
    now["t"] += LEASE + timedelta(seconds=1)
    b = claims.claim("session:s1", "worker-b", LEASE)
    assert results.put("j2", {"result": "a, late"}, fence=a) is False
    assert results.get("j2") is None
    assert results.put("j2", {"result": "b"}, fence=b) is True
    assert results.get("j2") == {"result": "b"}
    assert 0 < client.ttl("result:j2") <= 3600


def test_an_unfenced_put_still_works():
    results = ValkeyResults(fakeredis.FakeRedis())
    assert results.put("j1", {"result": "ok"}) is True
    assert results.get("j1") == {"result": "ok"}
