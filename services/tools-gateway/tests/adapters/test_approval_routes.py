"""The human side of P04: plain HTTP routes, outside MCP, for a person with supplychain/approve."""

from datetime import UTC, datetime

import pytest
from gateway_fakes import ITEMS, InMemoryInventoryRepository
from starlette.applications import Starlette
from starlette.testclient import TestClient

from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.model import APPROVE, READ, WRITE, Principal
from supplychain.tools_gateway.adapters.approval_routes import approval_routes
from supplychain.tools_gateway.adapters.memory import InMemoryPendingActions, InMemoryReorderLog
from supplychain.tools_gateway.application.use_cases import DecideAction, ListPending, RequestReorder

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
PEOPLE = {
    "sergio": Principal("panel", frozenset({APPROVE}), "sergio.supervisor", frozenset({"supervisor"})),
    "ana": Principal("panel", frozenset({APPROVE}), "ana.analista", frozenset({"analyst"})),
    "no-scope": Principal("panel", frozenset({READ}), "sergio.supervisor", frozenset({"supervisor"})),
    "agent": Principal("supervisor-client", frozenset({READ, WRITE})),  # the token the agent carries
}


class Verifier:
    def verify(self, token: str) -> Principal:
        if token not in PEOPLE:
            raise InvalidTokenError
        return PEOPLE[token]


@pytest.fixture
def world():
    actions = InMemoryPendingActions(lambda: NOW)
    log = InMemoryReorderLog()
    request = RequestReorder(InMemoryInventoryRepository(ITEMS), actions, clock=lambda: NOW)
    app = Starlette(
        routes=approval_routes(ListPending(actions), DecideAction(actions, log, lambda: NOW), Verifier())
    )
    pending_id = request("SKU-0001", 40, requested_by="supervisor-client").approval_id
    return TestClient(app), log, pending_id


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_supervisor_lists_and_approves_once(world):
    client, log, pending_id = world
    listed = client.get("/approvals", headers=auth("sergio")).json()["approvals"]
    assert [a["approval_id"] for a in listed] == [pending_id]
    r = client.post(f"/approvals/{pending_id}", json={"decision": "approve"}, headers=auth("sergio"))
    assert r.status_code == 200
    assert r.json()["decided_by"] == "sergio.supervisor"
    assert [w.approved_by for w in log.all()] == ["sergio.supervisor"]
    again = client.post(f"/approvals/{pending_id}", json={"decision": "approve"}, headers=auth("sergio"))
    assert again.status_code == 409
    assert len(log.all()) == 1


def test_rejection_writes_nothing(world):
    client, log, pending_id = world
    r = client.post(f"/approvals/{pending_id}", json={"decision": "reject"}, headers=auth("sergio"))
    assert (r.status_code, r.json()["decision"]) == (200, "reject")
    assert log.all() == []


@pytest.mark.parametrize(
    ("headers", "status"),
    [({}, 401), (auth("forged"), 401), (auth("ana"), 403), (auth("no-scope"), 403), (auth("agent"), 403)],
    ids=["no-token", "bad-token", "analyst-role", "no-approve-scope", "agent-token"],
)
def test_only_a_supervisor_with_the_approve_scope(world, headers, status):
    client, log, pending_id = world
    assert client.get("/approvals", headers=headers).status_code == status
    r = client.post(f"/approvals/{pending_id}", json={"decision": "approve"}, headers=headers)
    assert r.status_code == status
    assert log.all() == []


@pytest.mark.parametrize("body", [{"decision": "yes"}, {}, None])
def test_bad_decision(world, body):
    client, log, pending_id = world
    r = client.post(f"/approvals/{pending_id}", json=body, headers=auth("sergio"))
    assert r.status_code == 400
    assert log.all() == []


def test_unknown_id(world):
    client, log, _ = world
    r = client.post("/approvals/nope", json={"decision": "approve"}, headers=auth("sergio"))
    assert r.status_code == 404
    assert log.all() == []


class StoreThatChokes(InMemoryPendingActions):
    """Valkey keys ``approval:<id>``: an id like ``x:decision`` reads a key that is not an action."""

    def get(self, action_id):
        raise RuntimeError(f"WRONGTYPE for {action_id}")


@pytest.mark.parametrize("action_id", ["abc:decision", "a.b", "x" * 65, "a%20b"])
def test_an_id_that_is_not_an_approval_id_is_404_without_touching_the_store(action_id):
    actions = StoreThatChokes(lambda: NOW)
    app = Starlette(
        routes=approval_routes(
            ListPending(actions), DecideAction(actions, InMemoryReorderLog(), lambda: NOW), Verifier()
        )
    )
    r = TestClient(app).post(f"/approvals/{action_id}", json={"decision": "approve"}, headers=auth("sergio"))
    assert r.status_code == 404
