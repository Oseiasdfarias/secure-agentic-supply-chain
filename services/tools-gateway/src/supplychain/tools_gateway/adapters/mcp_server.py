"""Inbound adapter: exposes the use cases as MCP tools (streamable HTTP at /mcp).

Tool names follow the AgentCore Gateway convention ``<target>___<tool>``. Descriptions are written
for the LLM: the agent picks tools from them, so they say what comes back and when to use the tool.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import Any

from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import Context, MCPServer

from supplychain.security.auth.model import READ, WRITE
from supplychain.security.pii.errors import PiiBlockedError, SecurityLayerUnavailableError
from supplychain.security.pii.service import Pseudonymizer
from supplychain.tools_gateway.adapters.mcp_auth import McpTokenVerifier, current_principal, requires_scope
from supplychain.tools_gateway.application.errors import ToolError
from supplychain.tools_gateway.application.use_cases import UseCases

TOOL_NAMES = (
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
)

Json = dict[str, Any]
IDEMPOTENCY_HEADER = "idempotency-key"
_KEY = re.compile(r"[A-Za-z0-9._:-]{1,128}")


def request_key(ctx: Context) -> str:
    """The ``Idempotency-Key`` header of the HTTP request carrying this tool call; empty if absent or odd."""
    try:
        request = ctx.request_context.request
    except ValueError:  # called outside an MCP request (direct call_tool in tests)
        return ""
    value = request.headers.get(IDEMPOTENCY_HEADER, "") if request is not None else ""
    return value if _KEY.fullmatch(value) else ""


def _safe(call: Callable[[], Any], protect: Callable[[Any], Json] | None = None) -> Json:
    """Run a use case; a ToolError becomes an error result instead of breaking the MCP session.

    ``protect`` tokenizes a view's personal fields by structure before anything is serialised.
    """
    try:
        result = call()
    except ToolError as e:
        return {"error": str(e)}
    as_dict = protect or (lambda view: dict(view.to_dict()))
    if isinstance(result, list):
        return {"results": [as_dict(r) for r in result], "count": len(result)}
    return as_dict(result)


# Every tool sets structured_output=False: results travel as text only, so the PII boundary middleware
# sees (and pseudonymizes) all of them; a structuredContent copy would bypass it.
def build_server(
    uc: UseCases,
    token_verifier: McpTokenVerifier | None = None,
    auth: AuthSettings | None = None,
    middleware: Sequence[Any] = (),
    pseudonymizer: Pseudonymizer | None = None,
) -> MCPServer:
    """Every tool requires a scope. With ``token_verifier`` + ``auth`` the SDK also demands a bearer token."""
    server: MCPServer = MCPServer(
        "supply-chain-tools-gateway",
        instructions="Supply-chain tools for Rota Sul Logística: inventory, suppliers, orders and quality.",
        token_verifier=token_verifier,
        auth=auth,
        middleware=list(middleware),
    )

    def protect(view: Any) -> Json:
        """Personal fields → the caller's tokens (structural). Without a pseudonymizer, fail closed."""
        data = dict(view.to_dict())
        fields = getattr(view, "PERSONAL_FIELDS", {})
        if not fields:
            return data
        principal = current_principal()
        if pseudonymizer is None or principal is None:
            return {"error": "security layer unavailable"}
        try:
            return pseudonymizer.protect_fields(data, fields, principal.client_id)
        except (SecurityLayerUnavailableError, PiiBlockedError):
            return {"error": "security layer unavailable"}  # fail closed: never the raw view

    @server.tool(
        structured_output=False,
        name="inventory___get_item",
        description="Stock level of one product. Input: sku like 'SKU-0001'. Returns name, category, "
        "supplier_id, stock, reorder_point and needs_reorder.",
    )
    @requires_scope(READ)
    def get_item(sku: str) -> Json:
        return _safe(lambda: uc.get_item(sku))

    @server.tool(
        structured_output=False,
        name="inventory___list_low_stock",
        description="Products at or below their reorder point, most urgent first. Use for 'what should we "
        "reorder?' questions. Optional limit (1-50, default 10).",
    )
    @requires_scope(READ)
    def list_low_stock(limit: int = 10) -> Json:
        return _safe(lambda: uc.list_low_stock(limit))

    @server.tool(
        structured_output=False,
        name="suppliers___get_supplier",
        description="One supplier company by id like 'S001'. Returns company name, city, state (uf) and "
        "rating from 1 to 5.",
    )
    @requires_scope(READ)
    def get_supplier(supplier_id: str) -> Json:
        return _safe(lambda: uc.get_supplier(supplier_id))

    @server.tool(
        structured_output=False,
        name="suppliers___list_suppliers",
        description="All supplier companies with rating >= min_rating (1-5, default 1), best rated first. "
        "Use to list or compare suppliers.",
    )
    @requires_scope(READ)
    def list_suppliers(min_rating: int = 1) -> Json:
        return _safe(lambda: uc.list_suppliers(min_rating))

    @server.tool(
        structured_output=False,
        name="orders___get_order_status",
        description="Status of one order by id like 'O0001': placed, picked, shipped, delivered or returned, "
        "plus items, total units and creation date.",
    )
    @requires_scope(READ)
    def get_order_status(order_id: str) -> Json:
        return _safe(lambda: uc.get_order_status(order_id))

    @server.tool(
        structured_output=False,
        name="orders___list_orders_by_status",
        description="Orders with a given status (placed, picked, shipped, delivered, returned). Optional "
        "limit (1-50, default 20).",
    )
    @requires_scope(READ)
    def list_orders_by_status(status: str, limit: int = 20) -> Json:
        return _safe(lambda: uc.list_orders_by_status(status, limit))

    @server.tool(
        structured_output=False,
        name="quality___get_inspections",
        description="Quality inspections of received lots, optionally filtered by supplier_id ('S001') "
        "and/or sku ('SKU-0001'). Returns result (pass, fail, conditional), defect_rate and date.",
    )
    @requires_scope(READ)
    def get_inspections(supplier_id: str | None = None, sku: str | None = None, limit: int = 20) -> Json:
        return _safe(lambda: uc.get_inspections(supplier_id, sku, limit))

    @server.tool(
        structured_output=False,
        name="quality___supplier_quality_summary",
        description="Quality summary of one supplier ('S001'): number of inspections, pass rate, average "
        "defect rate and the SKUs that failed. Use to judge a supplier's quality.",
    )
    @requires_scope(READ)
    def supplier_quality_summary(supplier_id: str) -> Json:
        return _safe(lambda: uc.supplier_quality_summary(supplier_id))

    @server.tool(
        structured_output=False,
        name="inventory___request_reorder",
        description="Ask for a restock of a product (WRITE: needs the supplychain/write scope). "
        "Inputs: sku like 'SKU-0013' and qty (1-10000). Nothing is ordered yet: a human supervisor must "
        "approve it in the panel. Returns the pending request with its approval_id; tell the user it awaits "
        "approval. Only use when the user explicitly asks to reorder.",
    )
    @requires_scope(WRITE)
    def request_reorder(sku: str, qty: int, ctx: Context) -> Json:
        principal = current_principal()
        caller = principal.client_id if principal else "unknown"
        key = request_key(ctx)  # P12: the caller's per-question key, from a header the model never sees
        return _safe(lambda: uc.request_reorder(sku, qty, requested_by=caller, request_key=key))

    @server.tool(
        structured_output=False,
        name="approvals___get_status",
        description="What became of a reorder you asked for: pending, approved or rejected, when and by "
        "whom, and whether the order was placed. Input: the approval_id inventory___request_reorder "
        "returned. Read only: it cannot approve. Use it instead of asking for the same reorder again.",
    )
    @requires_scope(READ)
    def get_approval_status(approval_id: str) -> Json:
        principal = current_principal()
        caller = principal.client_id if principal else "unknown"
        return _safe(lambda: uc.get_approval_status(approval_id, requested_by=caller), protect)

    @server.tool(
        structured_output=False,
        name="orders___get_delivery_details",
        description="Who receives and who delivers one order ('O0001'): customer name and phone, delivery "
        "address, driver name and plate, carrier. Personal data comes back as pseudonyms like <PERSON_1>.",
    )
    @requires_scope(READ)
    def get_delivery_details(order_id: str) -> Json:
        return _safe(lambda: uc.get_delivery_details(order_id), protect)

    @server.tool(
        structured_output=False,
        name="customers___find_orders_by_cpf",
        description="Orders of the customer with a given CPF. Pass the CPF exactly as you received it, "
        "including pseudonyms like <CPF_1> (they are resolved securely). "
        "Returns the customer name and orders.",
    )
    @requires_scope(READ)
    def find_orders_by_cpf(cpf: str) -> Json:
        return _safe(lambda: uc.find_orders_by_customer_cpf(cpf), protect)

    return server
