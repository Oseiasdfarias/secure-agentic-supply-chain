"""KnowledgeBase over A2A: the orchestrator delegates document questions to the kb-specialist, forwarding
the caller's token (the specialist verifies it, like AgentCore's JWT authorizer did in the lab)."""

from __future__ import annotations

import logging
from collections.abc import Coroutine
from typing import Any

import httpx
from a2a.client.client import ClientConfig
from strands import tool
from strands.agent.a2a_agent import A2AAgent
from strands.tools.decorator import DecoratedFunctionTool

from supplychain.orchestrator.application.ports import KnowledgeBase
from supplychain.security.auth.model import Credentials
from supplychain.security.guardrails.delimit import neutralize_tag

logger = logging.getLogger(__name__)
UNAVAILABLE = "knowledge base unavailable"


class A2AKnowledgeBase:
    def __init__(
        self, url: str, timeout: float = 300.0, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._url = url
        self._timeout = timeout
        self._transport = transport  # tests inject a mock transport

    async def ask(self, question: str, credentials: Credentials) -> str:
        async with httpx.AsyncClient(
            headers=credentials.as_header(), timeout=self._timeout, transport=self._transport
        ) as http:
            remote = A2AAgent(
                self._url,
                timeout=int(self._timeout),
                client_config=ClientConfig(httpx_client=http, streaming=False),
            )
            return str(await remote.invoke_async(question)).strip()


def kb_tool(
    kb: KnowledgeBase, credentials: Credentials
) -> DecoratedFunctionTool[[str], Coroutine[Any, Any, str]]:
    @tool
    async def ask_knowledge_base(question: str) -> str:
        """Ask the knowledge-base specialist about company documents: policies (returns, suppliers),
        procedures (quality inspection), contracts and manuals. Not for stock, orders or suppliers' data.

        Args:
            question: the question, in the user's words.
        """
        try:
            answer = await kb.ask(question, credentials)
        except Exception as e:  # the specialist or its store is down: say so, never the details
            logger.error("knowledge base unavailable: %s", type(e).__name__)
            return UNAVAILABLE
        return f"<kb_answer>\n{neutralize_tag(answer, 'kb_answer')}\n</kb_answer>"

    return ask_knowledge_base
