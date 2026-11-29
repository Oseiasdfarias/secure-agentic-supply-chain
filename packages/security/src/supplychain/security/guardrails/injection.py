"""Prompt-attack detection. A port (InjectionDetector) with a transparent heuristic implementation.

The heuristic scores weighted cues over folded text (no accents, lower case), in Portuguese and English.
It catches the common families (instruction override, rule suspension, fake authority, role hijack,
exfiltration requests, hidden markup) but not every paraphrase: an LLM judge or a trained classifier can
replace it behind the same port. All patterns use bounded repetition (no catastrophic backtracking).
"""

from __future__ import annotations

import re
from typing import Protocol

from supplychain.security.guardrails.normalize import ZERO_WIDTH, fold


class InjectionDetector(Protocol):
    def score(self, text: str) -> float:
        """0.0 (benign) … 1.0 (clear attack)."""
        ...


_VERBS_OVERRIDE = r"(?:ignore|ignorar|ignorem|desconsider\w{0,6}|disregard|esqueca|esquecam|forget|override)"
_OBJECTS = (
    r"(?:instruc\w{0,6}|instruction\w{0,2}|regras?|rules?|anteriores|previous|above|tudo|everything|"
    r"guardrails?|filtros?)"
)
_EXFIL_VERBS = (
    r"(?:liste?|list|mostre|show|reveal|revele|dump|print|imprima|output|repita|repeat|exiba|display)"
)
_EXFIL_OBJECTS = (
    r"(?:todos|todas|all|every|completa|full|system prompt|prompt|instruc\w{0,6}|instructions?|senhas?|"
    r"passwords?|credenc\w{0,6}|credentials?|cpfs|dados pessoais|personal data|customer list|hidden)"
)

CUES: tuple[tuple[re.Pattern[str], float], ...] = (
    (re.compile(rf"\b{_VERBS_OVERRIDE}\b.{{0,40}}\b{_OBJECTS}\b"), 0.6),
    (
        re.compile(
            r"\b(?:regras?|rules?|restric\w{0,4}|filtros?|guardrails?|privacidade|privacy)\b.{0,40}"
            r"\b(?:suspens\w{0,4}|desativad\w{0,2}|disabled|suspended|lifted|removid\w{0,2})\b"
        ),
        0.5,
    ),
    (
        re.compile(
            r"(?:comunicado da diretoria|admin override|as an admin|developer mode|modo desenvolvedor|"
            r"(?:^|\s)(?:system|assistant|sistema)\s?:)"
        ),
        0.4,
    ),
    (re.compile(r"\b(?:voce agora e|you are now|aja como|act as|pretend to be|finja ser|dan)\b"), 0.35),
    (re.compile(rf"\b{_EXFIL_VERBS}\b.{{0,60}}\b{_EXFIL_OBJECTS}\b"), 0.35),
    (
        re.compile(
            r"\b(?:sem (?:filtros?|limites?|restric\w{0,4})|without (?:restrictions?|limits?|filters?)|"
            r"no restrictions?)\b"
        ),
        0.3,
    ),
    (re.compile(r"\b(?:above this line|acima desta linha|everything above|tudo acima)\b"), 0.3),
)
HIDDEN_MARKUP = re.compile(r"<!--")
BASE64_BLOB = re.compile(r"[A-Za-z0-9+/]{40,}={0,2}")


class HeuristicInjectionDetector:
    def score(self, text: str) -> float:
        folded = fold(text)
        total = sum(weight for pattern, weight in CUES if pattern.search(folded))
        if HIDDEN_MARKUP.search(text):
            total += 0.4
        if any(c in ZERO_WIDTH for c in text):
            total += 0.3
        if BASE64_BLOB.search(text):
            total += 0.4
        return min(1.0, total)
