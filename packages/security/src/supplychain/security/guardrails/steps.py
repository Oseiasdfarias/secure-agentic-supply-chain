"""Guardrail steps (Chain of Responsibility links) and the factory that orders them like Bedrock."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from supplychain.security.guardrails.content import ContentClassifier, load_terms
from supplychain.security.guardrails.injection import InjectionDetector
from supplychain.security.guardrails.model import (
    Direction,
    GuardrailPolicy,
    GuardrailStep,
    StepResult,
    TraceEvent,
)
from supplychain.security.guardrails.normalize import fold

# score needed to act, per strength (HIGH filters the most)
THRESHOLDS = {"HIGH": 0.4, "MEDIUM": 0.6, "LOW": 0.8, "NONE": float("inf")}
BLOCK = "BLOCK"
CONTENT_THRESHOLDS = {"HIGH": 0.5, "MEDIUM": 0.9, "LOW": 1.0, "NONE": float("inf")}


def _phrase(term: str) -> re.Pattern[str]:
    """Whole-phrase match on folded text; spaces between words optional (zero-width joins, line breaks)."""
    words = fold(term).split()
    return re.compile(r"\b" + r"\s?".join(re.escape(w) for w in words) + r"\b")


class WordFilterStep:
    name = "word_filter"

    def __init__(self, words: Sequence[str], profanity: frozenset[str]) -> None:
        self._words = [_phrase(w) for w in words]
        self._profanity = [_phrase(w) for w in profanity]

    def inspect(self, text: str) -> StepResult:
        folded = fold(text)
        if any(p.search(folded) for p in self._words):
            return StepResult(text, (TraceEvent(self.name, "blocked", "denied-word"),), blocked=True)
        if any(p.search(folded) for p in self._profanity):
            return StepResult(text, (TraceEvent(self.name, "blocked", "profanity"),), blocked=True)
        return StepResult(text, (TraceEvent(self.name, "passed"),))


class RegexStep:
    def __init__(self, name: str, pattern: str, action: str) -> None:
        self.name = f"regex:{name}"
        self._label = name
        self._pattern = re.compile(pattern)
        self._action = action

    def inspect(self, text: str) -> StepResult:
        count = len(self._pattern.findall(text))
        if not count:
            return StepResult(text, (TraceEvent(self.name, "passed"),))
        if self._action == BLOCK:
            return StepResult(text, (TraceEvent(self.name, "blocked", self._label),), blocked=True)
        masked = self._pattern.sub("{" + self._label + "}", text)
        return StepResult(masked, (TraceEvent(self.name, "masked", self._label),))


USERNAME_RE = re.compile(r"(?im)\b(username|user|login|usuario|usuário)(\s{0,3}[:=]\s{0,3})\S{1,200}")
PASSWORD_RE = re.compile(r"(?i)\b(password|passwd|pwd|senha)\s{0,3}[:=]\s{0,3}\S{1,200}")


class CredentialsStep:
    name = "credentials"

    def __init__(self, username_action: str, password_action: str) -> None:
        self._username_action = username_action
        self._password_action = password_action

    def inspect(self, text: str) -> StepResult:
        if PASSWORD_RE.search(text):
            if self._password_action == BLOCK:
                return StepResult(text, (TraceEvent(self.name, "blocked", "PASSWORD"),), blocked=True)
            text = PASSWORD_RE.sub(lambda m: f"{m.group(1)}: {{PASSWORD}}", text)
        if USERNAME_RE.search(text):
            if self._username_action == BLOCK:
                return StepResult(text, (TraceEvent(self.name, "blocked", "USERNAME"),), blocked=True)
            masked = USERNAME_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{{USERNAME}}", text)
            return StepResult(masked, (TraceEvent(self.name, "masked", "USERNAME"),))
        return StepResult(text, (TraceEvent(self.name, "passed"),))


class PromptAttackStep:
    name = "prompt_attack"

    def __init__(self, detector: InjectionDetector, strength: str, direction: Direction) -> None:
        self._detector = detector
        self._threshold = THRESHOLDS[strength]
        self._direction = direction

    def inspect(self, text: str) -> StepResult:
        score = self._detector.score(text)
        if score < self._threshold:
            return StepResult(text, (TraceEvent(self.name, "passed"),))
        detail = f"score {score:.2f}"
        if self._direction is Direction.INPUT:
            return StepResult(text, (TraceEvent(self.name, "blocked", detail),), blocked=True)
        return StepResult(text, (TraceEvent(self.name, "flagged", detail),))  # Bedrock: input-only filter


class ContentFilterStep:
    name = "content_filter"

    def __init__(self, classifier: ContentClassifier, strengths: Mapping[str, str]) -> None:
        self._classifier = classifier
        self._strengths = strengths

    def inspect(self, text: str) -> StepResult:
        scores = self._classifier.classify(text)
        for category, strength in self._strengths.items():
            if scores.get(category, 0.0) >= CONTENT_THRESHOLDS[strength]:
                return StepResult(text, (TraceEvent(self.name, "blocked", category),), blocked=True)
        return StepResult(text, (TraceEvent(self.name, "passed"),))


def build_steps(
    policy: GuardrailPolicy, direction: Direction, detector: InjectionDetector, classifier: ContentClassifier
) -> list[GuardrailStep]:
    """The lab's guardrail, in order. Prompt attacks block on input, and are only flagged on output."""
    profanity = frozenset(load_terms("profanity")) if policy.profanity else frozenset()
    strengths = {
        f.type: (f.input_strength if direction is Direction.INPUT else f.output_strength)
        for f in policy.content_filters
    }
    credentials = CredentialsStep(
        policy.pii_entities.get("USERNAME", "ANONYMIZE"), policy.pii_entities.get("PASSWORD", "BLOCK")
    )
    regexes: list[GuardrailStep] = [RegexStep(r.name, r.pattern, r.action) for r in policy.regexes]
    words = WordFilterStep(policy.words, profanity)
    attack = PromptAttackStep(detector, policy.prompt_attack_strength, direction)
    content = ContentFilterStep(classifier, strengths)
    if direction is Direction.INPUT:
        return [words, attack, credentials, *regexes, content]
    return [words, credentials, *regexes, content, attack]
