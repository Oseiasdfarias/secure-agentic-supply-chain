"""Adapter: Bedrock Guardrails (ApplyGuardrail) as a Judge (P10, ADR 0025).

On AWS the same ports and cascades as the local model judge (ADR 0015) take Bedrock's verdict instead: a
content filter that Bedrock BLOCKED becomes the verdict (PROMPT_ATTACK → attack, the four categories the
ports know → category). A detection Bedrock let through stays through: its configured strengths decide,
not a second threshold here. Categories the ports do not model (SEXUAL) are ignored. Any AWS error means
the judge is unavailable, so the heuristic decides (degrade, never turn off). One call per text: the
pipeline asks twice, and Bedrock bills per text unit.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from supplychain.security.guardrails.content import CATEGORIES
from supplychain.security.guardrails.judge import JudgeUnavailableError, Verdict

SOURCES = ("INPUT", "OUTPUT")


class BedrockGuardrailJudge:
    def __init__(
        self, client: Any, guardrail_id: str, version: str, source: str, cache_size: int = 512
    ) -> None:
        if source not in SOURCES:
            raise ValueError(f"source must be one of {SOURCES}")
        self._client, self._id, self._version, self._source = client, guardrail_id, version, source
        self._cache: OrderedDict[str, Verdict] = OrderedDict()
        self._size = cache_size

    def judge(self, text: str) -> Verdict:
        if text in self._cache:
            self._cache.move_to_end(text)
            return self._cache[text]
        try:
            response = self._client.apply_guardrail(
                guardrailIdentifier=self._id,
                guardrailVersion=self._version,
                source=self._source,
                content=[{"text": {"text": text}}],
            )
        except Exception as e:  # botocore ClientError, timeouts, no credentials: all mean "no verdict"
            raise JudgeUnavailableError(type(e).__name__) from e
        verdict = _verdict(response)
        self._cache[text] = verdict
        if len(self._cache) > self._size:
            self._cache.popitem(last=False)
        return verdict


def _verdict(response: dict[str, Any]) -> Verdict:
    blocked = [
        f["type"]
        for assessment in response.get("assessments", [])
        for f in assessment.get("contentPolicy", {}).get("filters", [])
        if f.get("action") == "BLOCKED"
    ]
    category = next((t for t in blocked if t in CATEGORIES), None)
    return Verdict(attack="PROMPT_ATTACK" in blocked, category=category)
