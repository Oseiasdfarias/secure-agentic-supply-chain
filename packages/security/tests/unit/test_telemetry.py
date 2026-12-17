import base64
import os

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import Status, StatusCode

from supplychain.security.telemetry import (
    ScrubbingSpanExporter,
    TelemetrySettings,
    basic_auth_header,
    setup_tracing,
)

CPF = "457.294.125-41"


def emit(exporter: InMemorySpanExporter) -> None:
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(ScrubbingSpanExporter(exporter)))
    tracer = provider.get_tracer("test")
    with tracer.start_as_current_span("execute_tool") as span:
        span.set_attribute("gen_ai.tool.call.arguments", f'{{"cpf": "{CPF}"}}')
        span.set_attribute("gen_ai.usage.input_tokens", 42)
        span.set_attribute("gen_ai.tool.name", "get_customer")
        span.add_event("gen_ai.tool.message", {"content": f"cliente {CPF}, email ana@x.com"})
        span.set_status(Status(StatusCode.ERROR, f"lookup failed for {CPF}"))


def test_scrubbing_exporter_masks_cpf_in_attributes_events_and_status() -> None:
    exporter = InMemorySpanExporter()
    emit(exporter)
    (span,) = exporter.get_finished_spans()
    dumped = repr(dict(span.attributes or {})) + repr([dict(e.attributes or {}) for e in span.events])
    dumped += span.status.description or ""
    assert CPF not in dumped
    assert "ana@x.com" not in dumped
    assert "[CPF]" in dumped


def test_scrubbing_exporter_keeps_numbers_and_non_pii_text() -> None:
    exporter = InMemorySpanExporter()
    emit(exporter)
    (span,) = exporter.get_finished_spans()
    assert span.attributes is not None
    assert span.attributes["gen_ai.usage.input_tokens"] == 42
    assert span.attributes["gen_ai.tool.name"] == "get_customer"
    assert span.name == "execute_tool"


def test_setup_without_endpoint_exports_nothing() -> None:
    assert setup_tracing("orchestrator", TelemetrySettings()) is None


def test_langfuse_keys_become_a_basic_auth_header() -> None:
    header = basic_auth_header("pk-lf-1", "sk-lf-2")
    assert header == "Basic " + base64.b64encode(b"pk-lf-1:sk-lf-2").decode()


def test_setup_with_an_exporter_installs_a_scrubbing_global_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OTEL_SEMCONV_STABILITY_OPT_IN", raising=False)
    exporter = InMemorySpanExporter()
    provider = setup_tracing("orchestrator", TelemetrySettings(), exporter=exporter, install=False)
    assert provider is not None
    with provider.get_tracer("t").start_as_current_span("chat") as span:
        span.set_attribute("prompt", f"meu cpf é {CPF}")
    (finished,) = exporter.get_finished_spans()
    assert CPF not in str(finished.attributes)
    assert finished.resource.attributes["service.name"] == "orchestrator"
    assert trace.get_tracer_provider() is not provider  # install=False leaves the global one alone


def test_content_off_turns_on_strands_redaction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OTEL_SEMCONV_STABILITY_OPT_IN", raising=False)
    setup_tracing(
        "orchestrator", TelemetrySettings(content="off"), exporter=InMemorySpanExporter(), install=False
    )
    assert "gen_ai_unredacted_attributes=" in os.environ["OTEL_SEMCONV_STABILITY_OPT_IN"]


def test_content_pseudonymized_leaves_strands_content_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OTEL_SEMCONV_STABILITY_OPT_IN", raising=False)
    setup_tracing(
        "orchestrator",
        TelemetrySettings(content="pseudonymized"),
        exporter=InMemorySpanExporter(),
        install=False,
    )
    assert "gen_ai_unredacted_attributes" not in os.environ.get("OTEL_SEMCONV_STABILITY_OPT_IN", "")


def test_an_unknown_content_policy_fails_at_startup() -> None:
    with pytest.raises(ValueError, match="TRACE_CONTENT"):
        TelemetrySettings(content="everything")


async def _asgi_call(app, headers):  # type: ignore[no-untyped-def]
    sent: list[dict[str, object]] = []

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    scope = {"type": "http", "method": "POST", "path": "/", "headers": headers}
    await app(scope, receive, send)
    return sent


def test_trace_context_middleware_continues_the_callers_trace() -> None:
    import asyncio

    from supplychain.security.telemetry import TraceContextMiddleware

    exporter = InMemorySpanExporter()
    provider = setup_tracing("kb-specialist", TelemetrySettings(), exporter=exporter, install=False)
    assert provider is not None
    seen: list[int] = []

    async def inner(scope, receive, send):  # type: ignore[no-untyped-def]
        seen.append(trace.get_current_span().get_span_context().trace_id)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    caller_trace = "4bf92f3577b34da6a3ce929d0e0e4736"
    traceparent = f"00-{caller_trace}-00f067aa0ba902b7-01".encode()
    app = TraceContextMiddleware(inner, "a2a.request", tracer_provider=provider)
    asyncio.run(_asgi_call(app, [(b"traceparent", traceparent)]))
    (span,) = exporter.get_finished_spans()
    assert format(span.context.trace_id, "032x") == caller_trace
    assert seen == [span.context.trace_id]
    assert span.attributes is not None
    assert span.attributes["http.response.status_code"] == 200


@pytest.mark.parametrize("bad", [b"garbage", b"00-zz-zz-01", b""])
def test_a_malformed_traceparent_starts_a_new_trace(bad: bytes) -> None:
    import asyncio

    from supplychain.security.telemetry import TraceContextMiddleware

    exporter = InMemorySpanExporter()
    provider = setup_tracing("kb-specialist", TelemetrySettings(), exporter=exporter, install=False)
    assert provider is not None

    async def inner(scope, receive, send):  # type: ignore[no-untyped-def]
        await send({"type": "http.response.start", "status": 200, "headers": []})

    asyncio.run(
        _asgi_call(
            TraceContextMiddleware(inner, "a2a.request", tracer_provider=provider), [(b"traceparent", bad)]
        )
    )
    (span,) = exporter.get_finished_spans()
    assert span.context.trace_id != 0
    assert span.parent is None


def test_an_unreachable_backend_never_slows_a_request_down() -> None:
    import time

    provider = setup_tracing("orchestrator", TelemetrySettings(endpoint="http://127.0.0.1:9"), install=False)
    assert provider is not None
    tracer = provider.get_tracer("t")
    started = time.perf_counter()
    for _ in range(50):
        with tracer.start_as_current_span("answer_question"):
            pass
    assert time.perf_counter() - started < 0.5  # the batch exporter works off the request path
    provider.shutdown()
