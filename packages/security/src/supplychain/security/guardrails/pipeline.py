"""Chain of Responsibility: each step inspects (and may transform or block) the text in turn."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from supplychain.security.guardrails.model import GuardrailStep, TraceEvent


@dataclass(frozen=True, slots=True)
class GuardrailOutcome:
    text: str
    blocked: bool
    trace: tuple[TraceEvent, ...]


class GuardrailPipeline:
    def __init__(self, steps: Sequence[GuardrailStep], blocked_message: str) -> None:
        self._steps = tuple(steps)
        self._blocked_message = blocked_message

    def run(self, text: str) -> GuardrailOutcome:
        trace: list[TraceEvent] = []
        for step in self._steps:
            result = step.inspect(text)
            trace.extend(result.events)
            if result.blocked:
                return GuardrailOutcome(self._blocked_message, True, tuple(trace))
            text = result.text
        return GuardrailOutcome(text, False, tuple(trace))
