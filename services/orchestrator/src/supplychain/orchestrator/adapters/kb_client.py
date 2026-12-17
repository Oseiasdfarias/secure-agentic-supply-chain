"""KnowledgeBase over A2A: the orchestrator delegates document questions to the kb-specialist, forwarding
the caller's token (the specialist verifies it, like AgentCore's JWT authorizer did in the lab)."""

from __future__ import annotations

import logging
from collections.abc import Coroutine
from typing import Any

import httpx
from a2a.client.client import ClientConfig
from opentelemetry import propagate
from strands import tool
from strands.agent.a2a_agent import A2AAgent
from strands.tools.decorator import DecoratedFunctionTool

from supplychain.orchestrator.application.ports import KnowledgeBase
from supplychain.orchestrator.application.resilience import Breakers, record
from supplychain.security.auth.model import Credentials
from supplychain.security.guardrails.delimit import neutralize_tag
from supplychain.security.guardrails.model import TraceEvent

logger = logging.getLogger(__name__)
UNAVAILABLE = (
    "knowledge base unavailable: answer with the other tools only, and say the documents were not consulted"
)
FAILED_ANSWERS = {"", "agent execution failed"}  # what the A2A client returns when the remote task failed


def same_origin(configured: str, announced: str) -> bool:
    """The agent card says where to send messages; the caller's token only goes to the configured origin."""
    a, b = httpx.URL(configured), httpx.URL(announced)
    return (a.scheme, a.host, a.port) == (b.scheme, b.host, b.port)


class UntrustedAgentCardError(Exception):
    pass


class A2AKnowledgeBase:
    def __init__(
        self, url: str, timeout: float = 300.0, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._url = url
        self._timeout = timeout
        self._transport = transport  # tests inject a mock transport

    async def ask(self, question: str, credentials: Credentials) -> str:
        headers = credentials.as_header()
        propagate.inject(headers)  # traceparent: the specialist's spans join this trace
        async with httpx.AsyncClient(
            headers=headers, timeout=self._timeout, transport=self._transport
        ) as http:
            remote = A2AAgent(
                self._url,
                timeout=int(self._timeout),
                client_config=ClientConfig(httpx_client=http, streaming=False),
            )
            card = await remote.get_agent_card()
            if not same_origin(self._url, card.url):  # a wrong or hostile card must not receive the token
                raise UntrustedAgentCardError
            return str(await remote.invoke_async(question)).strip()


def kb_tool(
    kb: KnowledgeBase, credentials: Credentials, breakers: Breakers | None = None
) -> DecoratedFunctionTool[[str], Coroutine[Any, Any, str]]:
    """No retry here: one specialist call runs its own model for up to minutes, and a second try would double
    the wait. A breaker instead: while the specialist keeps failing, the agent stops waiting for it (P06)."""
    breaker = (breakers or Breakers()).get("knowledge_base")

    def degraded(why: str) -> str:
        record(TraceEvent("knowledge_base", "degraded", why))
        return UNAVAILABLE

    @tool
    async def ask_knowledge_base(question: str) -> str:
        """Ask the knowledge-base specialist about company documents: policies (returns, suppliers),
        procedures (quality inspection), contracts and manuals. Not for stock, orders or suppliers' data.

        Args:
            question: the question, in the user's words.
        """
        if not breaker.allow():
            return degraded("circuit open")
        try:
            answer = await kb.ask(question, credentials)
        except Exception as e:  # the specialist or its store is down: say so, never the details
            logger.error("knowledge base unavailable: %s", type(e).__name__)
            breaker.failure()
            return degraded("unavailable")
        finally:
            breaker.release()  # a cancelled call must not hold a half-open trial
        if answer.strip().lower() in FAILED_ANSWERS:
            logger.error("knowledge base unavailable: the specialist's task failed")
            breaker.failure()
            return degraded("unavailable")
        breaker.success()
        return f"<kb_answer>\n{neutralize_tag(answer, 'kb_answer')}\n</kb_answer>"

    return ask_knowledge_base
