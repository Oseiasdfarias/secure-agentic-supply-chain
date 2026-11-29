"""Delimiting untrusted text inside a prompt (memory notes, retrieved documents).

A piece of data must not be able to close the element that marks it as data. Tags are removed until
nothing changes (so ``</mem</memory>ory>`` cannot rebuild one), on the canonical view of the text
(fullwidth brackets and invisible characters cannot disguise one either).
"""

from __future__ import annotations

import re

from supplychain.security.guardrails.normalize import canonical_with_map

MAX_PASSES = 50


def neutralize_tag(text: str, tag: str) -> str:
    pattern = re.compile(rf"<\s*/?\s*{re.escape(tag)}\b[^>]*>", re.IGNORECASE)
    out = canonical_with_map(text)[0]
    for _ in range(MAX_PASSES):
        cleaned = pattern.sub("", out)
        if cleaned == out:
            return cleaned
        out = cleaned
    return out.replace("<", "").replace(">", "")  # pathological nesting: drop every bracket
