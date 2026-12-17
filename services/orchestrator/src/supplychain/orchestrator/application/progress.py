"""Progress of one request, for a streaming caller (P07, ADR 0022).

A sink in a context variable: the use case and the adapters call ``emit`` at each step, and only a caller
that opened ``streaming`` receives anything. Threads started with a copy of the context (Strands runs its
loop that way) reach the same sink. Kinds: ``trace`` (a security-trace event), ``tool_call`` (a tool's
name, never its arguments) and ``status`` (the stage the request is in). The answer text is never progress:
it leaves once, in the final result, after the output guardrail.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

Sink = Callable[[str, dict[str, Any]], None]

_sink: ContextVar[Sink | None] = ContextVar("progress_sink", default=None)


def emit(kind: str, data: dict[str, Any]) -> None:
    """Report a step; without a streaming caller it is dropped."""
    sink = _sink.get()
    if sink is not None:
        sink(kind, data)


@contextmanager
def streaming(sink: Sink) -> Iterator[None]:
    token = _sink.set(sink)
    try:
        yield
    finally:
        _sink.reset(token)
