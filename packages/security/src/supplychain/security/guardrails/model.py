"""Guardrail building blocks: steps, results, trace events and the policy (no values ever in the trace)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

STRENGTHS = ("NONE", "LOW", "MEDIUM", "HIGH")


class Direction(StrEnum):
    INPUT = "INPUT"
    OUTPUT = "OUTPUT"


@dataclass(frozen=True, slots=True)
class TraceEvent:
    """What one layer did. ``detail`` is a type, a rule name or a count, never the matched value."""

    layer: str
    action: str  # passed | masked | pseudonymized | blocked | flagged
    detail: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"layer": self.layer, "action": self.action, "detail": self.detail}


@dataclass(frozen=True, slots=True)
class StepResult:
    text: str
    events: tuple[TraceEvent, ...] = ()
    blocked: bool = False


class GuardrailStep(Protocol):
    name: str

    def inspect(self, text: str) -> StepResult: ...


@dataclass(frozen=True, slots=True)
class ContentFilter:
    type: str  # HATE | INSULTS | MISCONDUCT | VIOLENCE
    input_strength: str
    output_strength: str


@dataclass(frozen=True, slots=True)
class RegexRule:
    name: str
    pattern: str
    action: str  # ANONYMIZE | BLOCK


@dataclass(frozen=True, slots=True)
class GuardrailPolicy:
    """Mirrors the CreateGuardrail request (field names in policy/guardrail.yaml)."""

    blocked_input_messaging: str
    blocked_outputs_messaging: str
    content_filters: tuple[ContentFilter, ...]
    words: tuple[str, ...]
    profanity: bool
    pii_entities: dict[str, str]  # USERNAME/PASSWORD -> ANONYMIZE/BLOCK
    regexes: tuple[RegexRule, ...]
    prompt_attack_strength: str
