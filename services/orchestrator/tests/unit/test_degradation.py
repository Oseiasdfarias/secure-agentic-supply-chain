"""P06: without the knowledge-base specialist the agent still answers, and says what it could not consult."""

import asyncio

from orchestrator_fakes import FakeChatAgent, FakeTokenVerifier, answer_question

from supplychain.orchestrator.adapters.kb_client import UNAVAILABLE, kb_tool
from supplychain.orchestrator.application.resilience import (
    Breakers,
    CircuitBreaker,
    collect_events,
    record,
)
from supplychain.orchestrator.application.use_cases import DEGRADED_NOTICE
from supplychain.security.auth.model import Credentials
from supplychain.security.guardrails.model import TraceEvent


class DownKb:
    def __init__(self) -> None:
        self.calls = 0

    async def ask(self, question, credentials):
        self.calls += 1
        raise ConnectionError("specialist down")


def ask(tool, question="return policy?"):
    return asyncio.run(tool._tool_func(question))


def test_a_failed_specialist_degrades_the_answer_and_is_traced():
    kb = DownKb()
    with collect_events() as events:
        reply = ask(kb_tool(kb, Credentials("t"), Breakers()))
    assert reply == UNAVAILABLE
    assert events == [TraceEvent("knowledge_base", "degraded", "unavailable")]


def test_an_open_circuit_skips_the_specialist():
    kb = DownKb()
    breakers = Breakers(lambda: CircuitBreaker(failure_threshold=1, reset_after_s=60))
    ask(kb_tool(kb, Credentials("t"), breakers))
    with collect_events() as events:
        reply = ask(kb_tool(kb, Credentials("t"), breakers))
    assert reply == UNAVAILABLE
    assert kb.calls == 1
    assert events == [TraceEvent("knowledge_base", "degraded", "circuit open")]


class DegradingAgent(FakeChatAgent):
    def answer(self, prompt, credentials, context=None):
        record(TraceEvent("knowledge_base", "degraded", "unavailable"))
        record(TraceEvent("model", "retried", "qwen2.5:3b attempt 2"))
        return super().answer(prompt, credentials, context)


def test_the_answer_says_it_was_degraded_and_the_trace_shows_why():
    caller = FakeTokenVerifier().verify("analyst-token")
    answer = answer_question(DegradingAgent("SKU-0013 has 120 units."))(
        "Stock and return policy?", caller, Credentials("analyst-token")
    )
    assert answer.text == f"SKU-0013 has 120 units.\n\n{DEGRADED_NOTICE}"
    actions = [(e.layer, e.action) for e in answer.trace]
    assert ("knowledge_base", "degraded") in actions
    assert ("model", "retried") in actions


def test_a_normal_answer_has_no_notice():
    caller = FakeTokenVerifier().verify("analyst-token")
    answer = answer_question(FakeChatAgent("fine"))("hi", caller, Credentials("analyst-token"))
    assert answer.text == "fine"
