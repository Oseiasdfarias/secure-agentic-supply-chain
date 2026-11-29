"""ChatAgent implemented with Strands: the model decides which MCP tools of the gateway to call."""

from __future__ import annotations

from strands import Agent
from strands.models import Model
from strands.tools.mcp import MCPClient

from supplychain.security.auth.model import Credentials

SYSTEM_PROMPT = """You are the supply-chain assistant of Rota Sul Logística.
Use the tools for every fact about the business; never invent ids, numbers, names or statuses.
Tools are grouped by prefix:
- inventory___ : stock levels and products that need reordering (SKU ids like SKU-0001)
- suppliers___ : supplier companies and their ratings (ids like S001)
- orders___    : order status and orders by status (ids like O0001)
- quality___   : quality inspections and a supplier's quality summary
Personal data appears as tokens like <CPF_1>, <PERSON_2> or <PHONE_1>: they stand for real values that
you must not see. Pass them to tools exactly as written, repeat them as they are, and never guess them.
If a tool returns an error, say so plainly. Answer briefly, in the user's language."""


class StrandsChatAgent:
    """A fresh Strands agent per question: stateless until memory arrives (M4)."""

    def __init__(
        self, model: Model, gateway_url: str, system_prompt: str = SYSTEM_PROMPT, startup_timeout: int = 30
    ) -> None:
        self._model = model
        self._gateway_url = gateway_url
        self._system_prompt = system_prompt
        self._startup_timeout = startup_timeout

    def answer(self, prompt: str, credentials: Credentials) -> str:
        # The caller's token is forwarded: the gateway checks every tool's scope against it.
        client = MCPClient(
            url=self._gateway_url, headers=credentials.as_header(), startup_timeout=self._startup_timeout
        )
        with client:
            agent = Agent(
                model=self._model,
                tools=client.list_tools_sync(),
                system_prompt=self._system_prompt,
                callback_handler=None,
            )
            return str(agent(prompt)).strip()
