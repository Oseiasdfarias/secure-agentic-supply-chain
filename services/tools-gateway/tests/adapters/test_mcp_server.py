import json
from pathlib import Path

import pytest
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken

from supplychain.security.auth.model import READ, WRITE
from supplychain.tools_gateway.adapters.jsonl import load_repositories
from supplychain.tools_gateway.adapters.mcp_server import TOOL_NAMES, build_server
from supplychain.tools_gateway.adapters.memory import InMemoryApprovalLedger
from supplychain.tools_gateway.main import _now, build_use_cases

ROOT = Path(__file__).resolve().parents[4]
DATA = ROOT / "data" / "generated"

EXPECTED = {
    "inventory___get_item",
    "inventory___list_low_stock",
    "suppliers___get_supplier",
    "suppliers___list_suppliers",
    "orders___get_order_status",
    "orders___list_orders_by_status",
    "quality___get_inspections",
    "quality___supplier_quality_summary",
    "inventory___request_reorder",
    "orders___get_delivery_details",
    "customers___find_orders_by_cpf",
    "approvals___get_status",
}

VALID_CALLS = {
    "inventory___get_item": {"sku": "SKU-0001"},
    "inventory___list_low_stock": {"limit": 50},
    "suppliers___get_supplier": {"supplier_id": "S001"},
    "suppliers___list_suppliers": {"min_rating": 1},
    "orders___get_order_status": {"order_id": "O0001"},
    "orders___list_orders_by_status": {"status": "shipped", "limit": 50},
    "quality___get_inspections": {"limit": 50},
    "quality___supplier_quality_summary": {"supplier_id": "S001"},
    "inventory___request_reorder": {"sku": "SKU-0013", "qty": 10},
}


@pytest.fixture(scope="module")
def server():
    return build_server(build_use_cases(load_repositories(DATA), InMemoryApprovalLedger(_now)))


@pytest.fixture(autouse=True)
def as_supervisor():
    """Direct server.call_tool has no HTTP layer: put an authenticated supervisor in the auth context."""
    token = AccessToken(token="t", client_id="supervisor-client", scopes=[READ, WRITE])
    reset = auth_context_var.set(AuthenticatedUser(token))
    yield
    auth_context_var.reset(reset)


def text_of(result) -> str:
    return " ".join(getattr(c, "text", "") for c in result.content)


@pytest.mark.anyio
async def test_lists_exactly_the_tools(server):
    names = {t.name for t in await server.list_tools()}
    assert names == EXPECTED == set(TOOL_NAMES)


@pytest.mark.anyio
async def test_every_tool_has_a_useful_description(server):
    for tool in await server.list_tools():
        assert tool.description is not None
        assert len(tool.description) >= 40, tool.name


@pytest.mark.anyio
async def test_get_item_returns_stock(server):
    result = await server.call_tool("inventory___get_item", {"sku": "SKU-0001"})
    assert '"stock"' in text_of(result)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("inventory___get_item", {"sku": "SKU-9999"}),
        ("suppliers___get_supplier", {"supplier_id": "S999"}),
        ("orders___get_order_status", {"order_id": "O9999"}),
        ("inventory___get_item", {"sku": "'; DROP"}),
    ],
)
async def test_unknown_ids_return_not_found_result(server, tool, args):
    result = await server.call_tool(tool, args)
    payload = json.loads(text_of(result))
    assert "error" in payload
    assert "not found" in payload["error"] or "invalid" in payload["error"]


def personal_values() -> set[str]:
    def rows(name: str) -> list[dict]:
        return [json.loads(line) for line in (DATA / f"{name}.jsonl").read_text().splitlines()]

    values: set[str] = set()
    for person in rows("customers") + rows("drivers"):
        values |= {
            person[k] for k in ("name", "cpf", "email", "phone", "address", "cnh", "plate") if k in person
        }
    for s in rows("suppliers"):
        values |= {s["contact_name"], s["contact_email"], s["contact_phone"], s["cnpj"]}
    values |= {q["inspector"] for q in rows("inspections")}
    return values


@pytest.mark.anyio
async def test_no_tool_output_contains_personal_data(server):
    secrets = personal_values()
    for tool, args in VALID_CALLS.items():
        text = text_of(await server.call_tool(tool, args))
        leaked = [v for v in secrets if v in text]
        assert leaked == [], tool


@pytest.mark.anyio
async def test_get_status_is_listed_with_read_scope_and_no_approve_tool_exists(server):
    names = {t.name for t in await server.list_tools()}
    assert "approvals___get_status" in names
    assert not {
        n for n in names if "approve" in n or "decide" in n
    }  # deciding is a person's act, never a tool
    token = AccessToken(token="r", client_id="analyst-client", scopes=[READ])
    reset = auth_context_var.set(AuthenticatedUser(token))
    try:
        text = text_of(await server.call_tool("approvals___get_status", {"approval_id": "nope"}))
    finally:
        auth_context_var.reset(reset)
    assert "approval not found" in text  # a read token reaches it; the id is just unknown
