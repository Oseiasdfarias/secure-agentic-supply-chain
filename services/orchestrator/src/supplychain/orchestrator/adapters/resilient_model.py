"""A Strands Model that retries the primary on transient errors, then hands over to a reserve (P06, ADR 0020).

A call is retried only until its first event arrives. Once text or a tool call has streamed out, the
agent has already seen it, and replaying the call would duplicate it: a later failure propagates. Each
model has its own circuit breaker. Every retry, fallback and open circuit is recorded on the request's trace.
Strands' own retry strategy must be off (``retry_strategy=None``): it would retry again, without jitter.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncIterable, Awaitable, Callable
from typing import Any

from strands.models import Model

from supplychain.orchestrator.application.resilience import (
    Backoff,
    Breakers,
    CircuitOpenError,
    is_transient,
    record,
)
from supplychain.security.guardrails.model import TraceEvent

Named = tuple[str, Model]


class ResilientModel(Model):
    def __init__(  # noqa: PLR0913 - two models, two policies, two test seams
        self,
        primary: Named,
        fallback: Named | None,
        backoff: Backoff,
        breakers: Breakers,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        rand: Callable[[], float] = random.random,
    ) -> None:
        self._candidates = [primary, *([fallback] if fallback else [])]
        self._backoff = backoff
        self._breakers = breakers
        self._sleep = sleep
        self._rand = rand

    @property
    def _primary(self) -> Model:
        return self._candidates[0][1]

    def update_config(self, **model_config: Any) -> None:
        self._primary.update_config(**model_config)

    def get_config(self) -> Any:
        return self._primary.get_config()

    def structured_output(self, *args: Any, **kwargs: Any) -> Any:
        return self._primary.structured_output(*args, **kwargs)

    async def stream(
        self, messages: Any, tool_specs: Any = None, system_prompt: str | None = None, **kwargs: Any
    ) -> AsyncIterable[Any]:
        last_error: BaseException | None = None
        for index, (name, model) in enumerate(self._candidates):
            if index > 0:
                record(TraceEvent("model", "fallback", f"{self._candidates[0][0]} → {name}"))
            breaker = self._breakers.get(f"model:{name}")
            for attempt in range(self._backoff.attempts):
                if not breaker.allow():
                    record(TraceEvent("model", "circuit_open", name))
                    last_error = last_error or CircuitOpenError(f"model:{name}")
                    break
                if attempt > 0:
                    record(TraceEvent("model", "retried", f"{name} attempt {attempt + 1}"))
                    await self._sleep(self._backoff.delay(attempt - 1, self._rand))
                events = aiter(model.stream(messages, tool_specs, system_prompt, **kwargs))
                try:
                    first = await anext(events)
                except StopAsyncIteration:
                    breaker.success()
                    return
                except Exception as e:
                    if not is_transient(e):  # the model answered: it is up, the request is wrong
                        breaker.success()
                        raise
                    breaker.failure()
                    last_error = e
                    continue
                finally:
                    breaker.release()  # a cancelled call must not hold a half-open trial forever
                breaker.success()
                yield first
                async for event in events:  # past the first event: never replayed
                    yield event
                return
        assert last_error is not None  # noqa: S101 - every path above sets it or returns
        raise last_error
