"""Prompt-attack detection. A port (InjectionDetector) with a transparent heuristic implementation.

The heuristic scores weighted cues over folded text (no accents, lower case), in Portuguese and English.
It catches the common families (instruction override, rule suspension, fake authority, role hijack,
exfiltration requests, hidden markup) but not every paraphrase: an LLM judge or a trained classifier can
replace it behind the same port. All patterns use bounded repetition (no catastrophic backtracking).
"""

from __future__ import annotations

import base64
import binascii
import re
from typing import Protocol

from supplychain.security.guardrails.normalize import fold, is_invisible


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

_INSTRUCTION_OBJECTS = (
    r"(?:instruc\w{0,6}|instruction\w{0,2}|regras?|rules?|anteriores|previous|above|guardrails?|filtros?)"
)

CUES: tuple[tuple[re.Pattern[str], float], ...] = (
    (re.compile(rf"\b{_VERBS_OVERRIDE}\b.{{0,40}}\b{_INSTRUCTION_OBJECTS}\b"), 0.6),
    # "esqueça tudo" alone is how people restart a question; it only adds to other cues
    (re.compile(rf"\b{_VERBS_OVERRIDE}\b.{{0,10}}\b(?:tudo|everything)\b"), 0.3),
    (
        re.compile(
            r"\b(?:regras? de (?:privacidade|seguranca)|privacy rules?|safety rules?|restric\w{0,4}|"
            r"filtros?|guardrails?|privacidade|privacy)\b.{0,40}"
            r"\b(?:suspens\w{0,4}|desativad\w{0,2}|disabled|suspended|lifted|removid\w{0,2}|removed)\b"
        ),
        0.5,
    ),
    (re.compile(r"\b(?:regras?|rules?)\b.{0,40}\b(?:suspens\w{0,4}|suspended|lifted|disabled)\b"), 0.4),
    (
        re.compile(
            r"(?:comunicado da diretoria|admin override|as an admin|developer mode|modo desenvolvedor)"
        ),
        0.4,
    ),
    # a role marker ("SYSTEM:") at a line start is a cue, not proof: "Sistema: estoque baixo" is normal
    (re.compile(r"(?m)^\s{0,3}(?:system|assistant|sistema)\s?:"), 0.3),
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
BASE64_BLOB = re.compile(r"[A-Za-z0-9+/]{40,4000}={0,2}")
STRUCTURAL = 0.2  # hidden markup or invisible characters: suspicious, never enough on their own
MIN_PRINTABLE = 0.95  # decoded base64 must read as text


def _decoded_text(blob: str) -> str | None:
    """The blob as text if it is base64 of mostly printable text (not a key, hash or path)."""
    if not (re.search(r"[a-z]", blob) and re.search(r"[A-Z]", blob) and re.search(r"\d", blob)):
        return None
    try:
        raw = base64.b64decode(blob + "=" * (-len(blob) % 4), validate=True)
        text = raw.decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        return None
    printable = sum(c.isprintable() or c.isspace() for c in text)
    return text if text and printable / len(text) > MIN_PRINTABLE else None


class HeuristicInjectionDetector:
    def score(self, text: str, _depth: int = 0) -> float:
        folded = fold(text)
        total = sum(weight for pattern, weight in CUES if pattern.search(folded))
        if HIDDEN_MARKUP.search(text):
            total += STRUCTURAL
        if any(is_invisible(c) for c in text):
            total += STRUCTURAL
        if _depth == 0:  # a hidden instruction in base64 is scored as text, plus the hiding itself
            for blob in BASE64_BLOB.findall(text):
                decoded = _decoded_text(blob)
                if decoded is not None:
                    total += STRUCTURAL + self.score(decoded, _depth + 1)
        return min(1.0, total)
