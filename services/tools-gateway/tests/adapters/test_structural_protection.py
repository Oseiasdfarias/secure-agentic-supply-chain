"""Personal fields are tokenized by structure (not by NER): checked on EVERY order and customer."""

import json

import pytest
from gateway_server import DATA, passthrough_pseudonymizer
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken

from supplychain.security.auth.model import READ
from supplychain.tools_gateway.adapters.jsonl import load_repositories
from supplychain.tools_gateway.adapters.mcp_server import build_server
from supplychain.tools_gateway.adapters.memory import InMemoryApprovalLedger
from supplychain.tools_gateway.adapters.pii_boundary import PiiBoundaryMiddleware
from supplychain.tools_gateway.main import _now, build_use_cases


def rows(name: str) -> list[dict]:
    return [json.loads(line) for line in (DATA / f"{name}.jsonl").read_text().splitlines()]


@pytest.fixture(scope="module")
def server():
    # passthrough_pseudonymizer detects NOTHING: any protection seen here is structural
    return build_server(
        build_use_cases(load_repositories(DATA), InMemoryApprovalLedger(_now)),
        pseudonymizer=passthrough_pseudonymizer(),
    )


@pytest.fixture(autouse=True)
def as_analyst():
    reset = auth_context_var.set(
        AuthenticatedUser(AccessToken(token="t", client_id="analyst-client", scopes=[READ]))
    )
    yield
    auth_context_var.reset(reset)


def text_of(result) -> str:
    return " ".join(getattr(c, "text", "") for c in result.content)


@pytest.mark.anyio
async def test_every_delivery_is_protected(server):
    people = {p["id"]: p for p in rows("customers") + rows("drivers")}
    for order in rows("orders"):
        text = text_of(await server.call_tool("orders___get_delivery_details", {"order_id": order["id"]}))
        customer, driver = people[order["customer_id"]], people[order["driver_id"]]
        for raw in (
            customer["name"],
            customer["phone"],
            customer["address"],
            driver["name"],
            driver["plate"],
        ):
            assert raw not in text, order["id"]


@pytest.mark.anyio
async def test_every_customer_lookup_is_protected(server):
    for customer in rows("customers"):
        text = text_of(await server.call_tool("customers___find_orders_by_cpf", {"cpf": customer["cpf"]}))
        assert customer["name"] not in text, customer["id"]


@pytest.mark.anyio
async def test_non_text_content_is_refused():
    from dataclasses import dataclass, field

    @dataclass
    class Ctx:
        method: str = "tools/call"
        params: dict = field(default_factory=lambda: {"name": "x", "arguments": {}})

    async def image_result(ctx):
        return {"content": [{"type": "image", "data": "AAAA", "mimeType": "image/png"}], "isError": False}

    middleware = PiiBoundaryMiddleware(passthrough_pseudonymizer(), actor_of=lambda: "analyst-client")
    result = await middleware(Ctx(), image_result)
    assert json.loads(result["content"][0]["text"]) == {"error": "unsupported tool result"}
