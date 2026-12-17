"""Tracing around the use case: one ``answer_question`` span per request, the security trace as its events.

The application layer stays free of OpenTelemetry; this decorator has the same call signature as
AnswerQuestion. The Strands agent opens its own spans (``invoke_agent``, ``chat``, ``execute_tool``) as
children of this one, and the MCP client carries the context to the gateway. Attributes are identifiers the
system already treats as non-personal: the session id and the OAuth client id (a persona, not a person).
"""

from __future__ import annotations

from collections.abc import Mapping

from opentelemetry import context, propagate, trace
from opentelemetry.trace import SpanKind, Status, StatusCode

from supplychain.orchestrator.application.use_cases import Answer, AnswerQuestion
from supplychain.security.auth.model import Credentials, Principal

tracer = trace.get_tracer("supplychain.orchestrator")


class TracedAnswerQuestion:
    def __init__(self, inner: AnswerQuestion) -> None:
        self._inner = inner

    def __call__(  # noqa: PLR0913 - AnswerQuestion's arguments plus the inbound trace carrier
        self,
        prompt: str,
        caller: Principal,
        credentials: Credentials,
        session_id: str | None = None,
        carrier: Mapping[str, str] | None = None,  # inbound headers: continue the caller's trace
        *,
        request_key: str | None = None,
    ) -> Answer:
        token = context.attach(propagate.extract(dict(carrier))) if carrier else None
        try:
            with tracer.start_as_current_span("answer_question", kind=SpanKind.SERVER) as span:
                span.set_attribute("langfuse.trace.name", "answer_question")
                span.set_attribute("user.id", caller.client_id)
                if session_id:
                    span.set_attribute("session.id", session_id)
                try:
                    answer = self._inner(prompt, caller, credentials, session_id, request_key=request_key)
                except Exception as e:
                    span.set_status(Status(StatusCode.ERROR, type(e).__name__))
                    raise
                for event in answer.trace:
                    span.add_event(
                        f"security.{event.layer}", {"action": event.action, "detail": event.detail}
                    )
                blocked = any(e.action == "blocked" for e in answer.trace)
                span.set_attribute("security.blocked", blocked)
                span.set_attribute("security.events", len(answer.trace))
                return answer
        finally:
            if token is not None:
                context.detach(token)
