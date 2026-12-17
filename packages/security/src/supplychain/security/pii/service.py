"""Pseudonymizer: replaces personal data with actor-scoped tokens, and resolves tokens back."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from supplychain.security.pii.errors import PiiBlockedError, SecurityLayerUnavailableError
from supplychain.security.pii.model import TOKEN, Finding, PiiType
from supplychain.security.pii.policy import Action, DataPolicy
from supplychain.security.pii.ports import PiiDetector, PseudonymVault


@dataclass(frozen=True, slots=True)
class Redaction:
    text: str
    counts: Mapping[PiiType, int]


class Pseudonymizer:
    def __init__(self, detector: PiiDetector, vault: PseudonymVault, policy: DataPolicy) -> None:
        self._detector = detector
        self._vault = vault
        self._policy = policy

    def pseudonymize(self, text: str, actor: str) -> Redaction:
        try:
            detected = self._detector.detect(text)
        except Exception as e:  # a broken detector must stop the request, never let raw text through
            raise SecurityLayerUnavailableError from e
        findings = _without_overlaps(_outside_tokens(detected, text))
        counts: Counter[PiiType] = Counter()
        replacements: list[tuple[Finding, str]] = []
        for f in sorted(findings, key=lambda f: f.start):  # tokens numbered in reading order
            action = self._policy.action_for(f.kind)
            if action is Action.ALLOW:
                continue
            if action is Action.BLOCK:
                raise PiiBlockedError(f.kind.value)
            value = text[f.start : f.end]
            token = (
                f"<{f.kind.value}>" if action is Action.MASK else self._vault.tokenize(actor, f.kind, value)
            )
            replacements.append((f, token))
            counts[f.kind] += 1
        out = text
        for f, token in reversed(replacements):  # right to left keeps the offsets valid
            out = out[: f.start] + token + out[f.end :]
        return Redaction(out, dict(counts))

    def vault_epoch(self) -> str:
        return self._vault.epoch()

    def resolve_text(self, text: str, actor: str) -> str:
        def real(match: re.Match[str]) -> str:
            token = match.group(0)
            value = self._vault.resolve(actor, token)
            return value if value is not None else token

        return TOKEN.sub(real, text)

    def protect_fields(
        self, data: Mapping[str, object], fields: Mapping[str, PiiType], actor: str
    ) -> dict[str, object]:
        """Tokenize fields that are personal by construction (structure, not detection)."""
        out = dict(data)
        for name, kind in fields.items():
            value = out.get(name)
            if isinstance(value, str) and value:
                action = self._policy.action_for(kind)
                if action is Action.BLOCK:
                    raise PiiBlockedError(kind.value)
                if action is Action.MASK:
                    out[name] = f"<{kind.value}>"
                elif action is Action.PSEUDONYMIZE:
                    out[name] = self._vault.tokenize(actor, kind, value)
        return out

    def resolve_value_with_map(self, value: object, actor: str) -> tuple[object, dict[str, str]]:
        """Resolve tokens in tool arguments and remember value → token, to re-tokenize any echo."""
        echoes: dict[str, str] = {}

        def real(match: re.Match[str]) -> str:
            token = match.group(0)
            resolved = self._vault.resolve(actor, token)
            if resolved is None:
                return token
            echoes[resolved] = token
            return resolved

        def walk(v: object) -> object:
            if isinstance(v, str):
                return TOKEN.sub(real, v)
            if isinstance(v, list):
                return [walk(x) for x in v]
            if isinstance(v, dict):
                return {k: walk(x) for k, x in v.items()}
            return v

        return walk(value), echoes

    @staticmethod
    def retokenize_echoes(text: str, echoes: Mapping[str, str]) -> str:
        """Put back the tokens of values that were resolved for this call (longest first)."""
        for value in sorted(echoes, key=len, reverse=True):
            text = text.replace(value, echoes[value])
        return text

    def resolve_value(self, value: object, actor: str) -> object:
        """Resolve tokens inside tool arguments (strings, lists, dicts), leaving other values untouched."""
        if isinstance(value, str):
            return self.resolve_text(value, actor)
        if isinstance(value, list):
            return [self.resolve_value(v, actor) for v in value]
        if isinstance(value, dict):
            return {k: self.resolve_value(v, actor) for k, v in value.items()}
        return value


def _outside_tokens(findings: list[Finding], text: str) -> list[Finding]:
    """Ignore detections inside existing tokens (<CPF_1> must never be re-pseudonymized)."""
    spans = [(m.start(), m.end()) for m in TOKEN.finditer(text)]
    return [f for f in findings if not any(f.start < end and start < f.end for start, end in spans)]


def _without_overlaps(findings: list[Finding]) -> list[Finding]:
    """Keep the longest span among overlapping ones; on equal length, the higher score."""
    kept: list[Finding] = []
    for f in sorted(findings, key=lambda f: (-f.length, -f.score, f.start)):
        if all(f.end <= k.start or k.end <= f.start for k in kept):
            kept.append(f)
    return kept
