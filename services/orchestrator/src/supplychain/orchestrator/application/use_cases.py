"""AnswerQuestion: the security pipeline around the agent, with a trace of what each layer did.

authorize → validate → input guardrail → pseudonymize → recall memory → agent → output guardrail
→ re-pseudonymize → store the (pseudonymized) turn in memory
"""

from __future__ import annotations

import secrets
from collections.abc import Iterable
from dataclasses import dataclass, replace

from supplychain.orchestrator.application.errors import (
    AgentUnavailableError,
    BudgetExceededError,
    InvalidPromptError,
)
from supplychain.orchestrator.application.memory import (
    AgentContext,
    ConversationMemory,
    memory_actor,
    validate_session_id,
)
from supplychain.orchestrator.application.ports import ChatAgent
from supplychain.orchestrator.application.progress import emit
from supplychain.orchestrator.application.resilience import collect_events
from supplychain.security.auth.model import READ, Credentials, Principal
from supplychain.security.auth.policy import authorize
from supplychain.security.guardrails.model import TraceEvent
from supplychain.security.guardrails.pipeline import GuardrailOutcome, GuardrailPipeline
from supplychain.security.pii.errors import SecurityLayerUnavailableError
from supplychain.security.pii.service import Pseudonymizer, Redaction
from supplychain.security.routing import ModelRoutingPolicy

DEFAULT_MAX_CHARS = 4000
BUDGET_MESSAGE = "This request needed more steps than allowed. Try a narrower question."
# A small model sometimes ends its turn without a word: say so, and keep the blank out of the conversation.
EMPTY_MESSAGE = "The model returned an empty answer. Please ask again."
# Added by the application, never left to the model: a degraded answer must say so every time (P06).
DEGRADED_NOTICE = "Note: company documents could not be consulted right now; this answer uses live data only."


@dataclass(frozen=True, slots=True)
class Answer:
    text: str
    trace: tuple[TraceEvent, ...] = ()  # what each security layer did (types and rule names, never values)


def _pii_events(layer: str, redaction: Redaction) -> list[TraceEvent]:
    return [TraceEvent(layer, "pseudonymized", f"{kind.value} x{n}") for kind, n in redaction.counts.items()]


def _add(trace: list[TraceEvent], events: Iterable[TraceEvent]) -> None:
    """Append to the trace and report each event to a streaming caller as it happens (P07)."""
    for event in events:
        trace.append(event)
        emit("trace", event.to_dict())


def _guard(pipeline: GuardrailPipeline, text: str) -> GuardrailOutcome:
    """A broken guardrail stops the request (fail closed), reported like any security-layer failure."""
    try:
        return pipeline.run(text)
    except Exception as e:
        raise SecurityLayerUnavailableError from e


class AnswerQuestion:
    def __init__(  # noqa: PLR0913 - the agent, the security layers and three options
        self,
        agent: ChatAgent,
        pseudonymizer: Pseudonymizer,
        guardrails: tuple[GuardrailPipeline, GuardrailPipeline],  # (input, output)
        *,
        max_chars: int = DEFAULT_MAX_CHARS,
        memory: ConversationMemory | None = None,
        routing: tuple[ModelRoutingPolicy, str] | None = None,  # (policy, preferred model alias), P11
    ) -> None:
        self._routing = routing
        self._memory = memory
        self._agent = agent
        self._pseudonymizer = pseudonymizer
        self._input, self._output = guardrails
        self._max_chars = max_chars

    def __call__(
        self,
        prompt: str,
        caller: Principal,
        credentials: Credentials,
        session_id: str | None = None,
        *,
        request_key: str | None = None,  # P12: the question's idempotency key (a queue message id)
    ) -> Answer:
        authorize(caller, READ)  # defence in depth: the inbound middleware checks it too
        session = validate_session_id(session_id)
        text = prompt.strip()
        if not text:
            raise InvalidPromptError("empty prompt")
        if len(text) > self._max_chars:
            raise InvalidPromptError("prompt too long")

        emit("status", {"stage": "checking_input"})
        checked = _guard(self._input, text)
        trace: list[TraceEvent] = []
        _add(trace, checked.trace)
        if checked.blocked:  # blocked input never reaches the model
            return Answer(checked.text, tuple(trace))

        # Personal data never reaches the model. Vault/detector failure propagates: fail closed.
        redaction = self._pseudonymizer.pseudonymize(checked.text, caller.client_id)
        _add(trace, _pii_events("pii", redaction))
        context = AgentContext()
        if self._memory is not None:  # keyed by the verified caller and person, never by the payload
            context, recalled = self._memory.recall(memory_actor(caller), session, redaction.text)
            _add(trace, recalled)
        # one key per question: retries inside it share the key, a redelivery of it reuses it
        context = replace(
            context, request_key=request_key or secrets.token_urlsafe(16), actor=caller.client_id
        )
        if self._routing is not None:  # P11: the data decides where the model may run, never the prompt
            policy, preferred = self._routing
            seen = [redaction.text, *(t.text for t in context.history), *context.notes]
            route = policy.route(preferred, seen)
            context = replace(context, model_alias=route.model)
            _add(
                trace,
                [
                    TraceEvent("model_route", "rerouted", f"{preferred} → {route.model} ({route.reason})")
                    if route.rerouted
                    else TraceEvent("model_route", "passed", route.model)
                ],
            )
        emit("status", {"stage": "thinking"})
        try:
            with collect_events() as resilience:  # retries, fallbacks, open circuits, degradations (P06)
                reply = self._agent.answer(redaction.text, credentials, context)
        except BudgetExceededError as e:  # a clean stop: nothing half-done is returned (OWASP LLM10)
            _add(trace, [*resilience, TraceEvent("budget", "stopped", e.reason)])
            return Answer(BUDGET_MESSAGE, tuple(trace))
        except Exception as e:  # any failure below (model, network, MCP) is reported the same way
            raise AgentUnavailableError("agent unavailable") from e
        _add(trace, resilience)
        if not reply.strip():
            _add(trace, [TraceEvent("model", "empty")])
            return Answer(EMPTY_MESSAGE, tuple(trace))
        degraded = any(e.action == "degraded" for e in resilience)

        emit("status", {"stage": "checking_answer"})
        released = _guard(self._output, reply)
        _add(trace, released.trace)
        if released.blocked:
            return Answer(released.text, tuple(trace))
        residual = self._pseudonymizer.pseudonymize(
            released.text, caller.client_id
        )  # values the model leaked
        _add(trace, _pii_events("pii_output", residual))
        flagged = any(e.action == "flagged" for e in released.trace)
        if self._memory is not None and not flagged:  # only clean, released, pseudonymized text is remembered
            exchange = (redaction.text, residual.text, tuple(trace))
            _add(trace, self._memory.remember(memory_actor(caller), session, *exchange))
        text = f"{residual.text}\n\n{DEGRADED_NOTICE}" if degraded else residual.text
        return Answer(text, tuple(trace))
