"""The gateway over real HTTP: bearer auth, per-tool scopes, DNS-rebinding protection."""

import json

import httpx
import pytest
from gateway_server import DATA, FakeTokenVerifier, call, passthrough_pseudonymizer, running

from supplychain.tools_gateway.main import Settings, build

SETTINGS = Settings(
    data_dir=DATA,
    keycloak_issuer="http://localhost:8180/realms/supplychain",
    keycloak_jwks_url="http://unused",
    allowed_clients="analyst-client,supervisor-client",
)


@pytest.fixture(scope="module")
def gateway():
    gateway = build(
        SETTINGS,
        verifier=FakeTokenVerifier(),
        pseudonymizer=passthrough_pseudonymizer(),
        approval_verifier=FakeTokenVerifier(),
    )
    with running(gateway.app) as url:
        yield url, gateway


def test_no_token_is_401(gateway):
    url, _ = gateway
    response = httpx.post(
        f"{url}/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={"Accept": "application/json, text/event-stream"},
    )
    assert response.status_code == 401


def test_invalid_token_is_401(gateway):
    url, _ = gateway
    response = httpx.post(f"{url}/mcp", json={}, headers={"Authorization": "Bearer forged"})
    assert response.status_code == 401


@pytest.mark.anyio
async def test_read_tools_work_for_both_personas(gateway):
    url, _ = gateway
    for token in ("analyst-token", "supervisor-token"):
        assert '"stock"' in await call(url, token, "inventory___get_item", {"sku": "SKU-0001"})


def test_token_without_read_scope_is_403(gateway):
    """The SDK enforces the server-wide required scope (READ) before any tool runs."""
    url, _ = gateway
    headers = {"Authorization": "Bearer no-scope-token", "Accept": "application/json, text/event-stream"}
    response = httpx.post(f"{url}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers=headers)
    assert response.status_code == 403


@pytest.mark.anyio
async def test_analyst_cannot_request_reorder(gateway):
    url, state = gateway
    before = len(state.reorder_log.all())
    text = await call(url, "analyst-token", "inventory___request_reorder", {"sku": "SKU-0013", "qty": 50})
    assert json.loads(text) == {"error": "forbidden: requires supplychain/write"}
    assert len(state.reorder_log.all()) == before


@pytest.mark.anyio
async def test_supervisor_reorder_waits_for_approval_with_token_identity(gateway):
    url, state = gateway
    before = len(state.reorder_log.all())
    text = await call(
        url,
        "supervisor-token",
        "inventory___request_reorder",
        {"sku": "SKU-0013", "qty": 50, "requested_by": "someone-else"},
    )
    reply = json.loads(text)
    assert reply["requested_by"] == "supervisor-client"
    assert reply["status"] == "pending_approval"
    assert len(state.reorder_log.all()) == before  # nothing ordered until a human approves
    [pending] = [a for a in state.approvals.pending() if a.id == reply["approval_id"]]
    assert pending.requested_by == "supervisor-client"


def test_dns_rebinding_host_is_rejected(gateway):
    """Even with a valid token, a request for another Host (DNS rebinding) is refused."""
    url, _ = gateway
    headers = {
        "Host": "evil.example",
        "Authorization": "Bearer analyst-token",
        "Accept": "application/json, text/event-stream",
    }
    response = httpx.post(f"{url}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers=headers)
    assert response.status_code in (403, 421)


@pytest.mark.parametrize(
    ("token", "status"), [(None, 401), ("supervisor-token", 403), ("analyst-token", 403)]
)
def test_the_agents_tokens_cannot_reach_the_approval_routes(gateway, token, status):
    """Approval lives next to /mcp but is no tool, and the persona tokens the agent carries are refused."""
    url, state = gateway
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    assert httpx.get(f"{url}/approvals", headers=headers).status_code == status
    before = len(state.reorder_log.all())
    r = httpx.post(f"{url}/approvals/anything", json={"decision": "approve"}, headers=headers)
    assert r.status_code == status
    assert len(state.reorder_log.all()) == before


@pytest.mark.anyio
async def test_the_same_idempotency_key_never_creates_a_second_request(gateway):
    """P12: a redelivered question (same Idempotency-Key) gets the first pending action back."""
    url, _ = gateway
    args = {"sku": "SKU-0013", "qty": 77}
    key = {"Idempotency-Key": "msg-77"}
    first = json.loads(await call(url, "supervisor-token", "inventory___request_reorder", args, key))
    again = json.loads(await call(url, "supervisor-token", "inventory___request_reorder", args, key))
    assert again["approval_id"] == first["approval_id"]
    assert again["replayed"] is True
    other = json.loads(await call(url, "supervisor-token", "inventory___request_reorder", args))
    assert other["approval_id"] != first["approval_id"]  # no key: a new request
