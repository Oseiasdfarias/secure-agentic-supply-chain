"""OpenTelemetry setup shared by the services, with a last line of defence against personal data in spans.

The services speak only OpenTelemetry; where the spans go (Langfuse locally, AgentCore Observability on AWS,
any OTLP backend) is the endpoint's business. Three rules:
- no endpoint, no exporter: tracing costs nothing until it is configured;
- message content stays out of spans by default (Strands' own redaction, ``TRACE_CONTENT=off``). With
  ``pseudonymized`` the text goes in, and it is the pseudonymized text, since the model never sees more;
- every exported span is a scrubbed copy: the same regexes that keep identifiers out of log lines run over
  every string attribute, event attribute and status message (``ScrubbingSpanExporter``).
"""

from __future__ import annotations

import base64
import os
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from opentelemetry import propagate, trace
from opentelemetry.baggage.propagation import W3CBaggagePropagator
from opentelemetry.propagators.composite import CompositePropagator
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import Event, ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.trace import SpanKind, Status
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from opentelemetry.util.types import Attributes, AttributeValue

from supplychain.security.logging_filter import anonymize

CONTENT_POLICIES = ("off", "pseudonymized")
OPT_IN = "OTEL_SEMCONV_STABILITY_OPT_IN"
REDACT_ALL = "gen_ai_unredacted_attributes="  # Strands: an empty allow-list redacts every content attribute


def scrub(value: str) -> str:
    return anonymize(value)


def _scrub_value(value: AttributeValue) -> AttributeValue:
    if isinstance(value, str):
        return scrub(value)
    if isinstance(value, Sequence) and value and isinstance(value[0], str):
        return [scrub(str(v)) for v in value]
    return value


def _scrub_attributes(attributes: Attributes) -> dict[str, AttributeValue]:
    return {k: _scrub_value(v) for k, v in (attributes or {}).items()}


def scrubbed(span: ReadableSpan) -> ReadableSpan:
    """A copy of the span with every string attribute, event attribute and status message scrubbed."""
    status = span.status
    if status.description:
        status = Status(status.status_code, scrub(status.description))
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=_scrub_attributes(span.attributes),
        events=[Event(e.name, _scrub_attributes(e.attributes), e.timestamp) for e in span.events],
        links=span.links,
        kind=span.kind,
        status=status,
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


class ScrubbingSpanExporter(SpanExporter):
    def __init__(self, inner: SpanExporter) -> None:
        self._inner = inner

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self._inner.export([scrubbed(s) for s in spans])

    def shutdown(self) -> None:
        self._inner.shutdown()

    def force_flush(self, timeout_millis: int = 30_000) -> bool:
        return self._inner.force_flush(timeout_millis)


@dataclass(frozen=True, slots=True)
class TelemetrySettings:
    endpoint: str = ""  # OTLP/HTTP base URL, e.g. http://localhost:3100/api/public/otel for Langfuse
    headers: str = ""  # "k1=v1,k2=v2", as OTEL_EXPORTER_OTLP_HEADERS
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    content: str = "off"  # TRACE_CONTENT: off | pseudonymized

    def __post_init__(self) -> None:
        if self.content not in CONTENT_POLICIES:
            raise ValueError(f"TRACE_CONTENT must be one of {CONTENT_POLICIES}, not {self.content!r}")

    def header_map(self) -> dict[str, str]:
        pairs = (p.split("=", 1) for p in self.headers.split(",") if "=" in p)
        headers = {k.strip(): v.strip() for k, v in pairs}
        if self.langfuse_public_key and self.langfuse_secret_key and "Authorization" not in headers:
            headers["Authorization"] = basic_auth_header(self.langfuse_public_key, self.langfuse_secret_key)
        return headers


def basic_auth_header(public: str, secret: str) -> str:
    """Langfuse's OTLP endpoint takes the project keys as HTTP Basic credentials."""
    return "Basic " + base64.b64encode(f"{public}:{secret}".encode()).decode()


def _apply_content_policy(content: str) -> None:
    current = os.environ.get(OPT_IN, "")
    if content == "off" and "gen_ai_unredacted_attributes" not in current:
        os.environ[OPT_IN] = ",".join(t for t in (current, REDACT_ALL) if t)


def _otlp_exporter(s: TelemetrySettings) -> SpanExporter:
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter  # noqa: PLC0415

    return OTLPSpanExporter(endpoint=s.endpoint.rstrip("/") + "/v1/traces", headers=s.header_map(), timeout=5)


def setup_tracing(
    service: str,
    s: TelemetrySettings,
    exporter: SpanExporter | None = None,
    install: bool = True,
    resource_attributes: Mapping[str, str] | None = None,
) -> TracerProvider | None:
    """The tracer provider for ``service``, or None when there is nowhere to send spans.

    An injected exporter (tests) is wrapped and flushed span by span; the OTLP one is batched in a background
    thread, so an unreachable backend never slows a request down.
    """
    if exporter is None and not s.endpoint:
        return None
    _apply_content_policy(s.content)
    resource = Resource.create(
        {"service.name": service, "deployment.environment": "local", **(resource_attributes or {})}
    )
    provider = TracerProvider(resource=resource)
    if exporter is not None:
        provider.add_span_processor(SimpleSpanProcessor(ScrubbingSpanExporter(exporter)))
    else:
        provider.add_span_processor(BatchSpanProcessor(ScrubbingSpanExporter(_otlp_exporter(s))))
    if install:
        trace.set_tracer_provider(provider)
        propagate.set_global_textmap(
            CompositePropagator([TraceContextTextMapPropagator(), W3CBaggagePropagator()])
        )
    return provider


ASGIApp = Callable[
    [dict[str, Any], Callable[[], Awaitable[Any]], Callable[[Any], Awaitable[None]]], Awaitable[None]
]


class TraceContextMiddleware:
    """Pure ASGI: continue the caller's trace (W3C ``traceparent``) in a SERVER span around each request.

    A missing or malformed header starts a new trace; it never fails the request.
    """

    def __init__(self, app: ASGIApp, span_name: str, tracer_provider: TracerProvider | None = None) -> None:
        self._app = app
        self._span_name = span_name
        self._tracer = (tracer_provider or trace.get_tracer_provider()).get_tracer("supplychain.asgi")

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[Any]],
        send: Callable[[Any], Awaitable[None]],
    ) -> None:
        if scope.get("type") != "http":
            await self._app(scope, receive, send)
            return
        carrier = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        parent = propagate.extract(carrier)
        with self._tracer.start_as_current_span(
            self._span_name, context=parent, kind=SpanKind.SERVER
        ) as span:
            span.set_attribute("http.request.method", str(scope.get("method", "")))
            span.set_attribute("url.path", str(scope.get("path", "")))

            async def traced_send(message: Any) -> None:
                if message.get("type") == "http.response.start":
                    span.set_attribute("http.response.status_code", int(message.get("status", 0)))
                await send(message)

            await self._app(scope, receive, traced_send)
