"""Adapter: load policy/guardrail.yaml (CreateGuardrail field names) into a GuardrailPolicy."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from supplychain.security.guardrails.model import STRENGTHS, ContentFilter, GuardrailPolicy, RegexRule

CONTENT_TYPES = {"HATE", "INSULTS", "MISCONDUCT", "VIOLENCE"}
ACTIONS = {"ANONYMIZE", "BLOCK"}


def _strength(value: Any) -> str:
    if value not in STRENGTHS:
        raise ValueError(f"invalid strength {value!r}; use one of {STRENGTHS}")
    return str(value)


def _action(value: Any) -> str:
    if value not in ACTIONS:
        raise ValueError(f"invalid action {value!r}; use one of {sorted(ACTIONS)}")
    return str(value)


_REPEATS = {"MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"}


def _children(op: str, arg: Any) -> list[Any]:
    if op in _REPEATS:
        return [arg[2]]
    if op == "SUBPATTERN":
        return [arg[-1]]
    if op == "BRANCH":
        return list(arg[1])
    return []


def _has_repeat(items: Any, nested: bool) -> bool:
    """True if a repeat (max > 1) appears inside another one: the shape of catastrophic backtracking."""
    for op, arg in items:
        name = str(op)
        repeats = name in _REPEATS and (arg[1] is re._constants.MAXREPEAT or arg[1] > 1)  # type: ignore[attr-defined]
        if repeats and nested:
            return True
        if any(_has_repeat(child, nested or repeats) for child in _children(name, arg)):
            return True
    return False


def _safe_pattern(pattern: str) -> str:
    """Policy regexes run on every model output: reject patterns that can backtrack exponentially."""
    try:
        parsed = re._parser.parse(pattern)  # type: ignore[attr-defined]
    except re.error as e:
        raise ValueError(f"invalid regex {pattern!r}: {e}") from e
    if _has_repeat(parsed, False):
        raise ValueError(f"regex {pattern!r} has a nested quantifier (catastrophic backtracking)")
    return pattern


def load_guardrail_policy(path: Path) -> GuardrailPolicy:
    raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    content = raw["contentPolicyConfig"]["filtersConfig"]
    for f in content:
        if f["type"] not in CONTENT_TYPES:
            raise ValueError(f"unknown content filter type {f['type']!r}")
    words = raw["wordPolicyConfig"]
    sensitive = raw["sensitiveInformationPolicyConfig"]
    return GuardrailPolicy(
        blocked_input_messaging=raw["blockedInputMessaging"],
        blocked_outputs_messaging=raw["blockedOutputsMessaging"],
        content_filters=tuple(
            ContentFilter(f["type"], _strength(f["inputStrength"]), _strength(f["outputStrength"]))
            for f in content
        ),
        words=tuple(w["text"] for w in words.get("wordsConfig", [])),
        profanity=any(m["type"] == "PROFANITY" for m in words.get("managedWordListsConfig", [])),
        pii_entities={e["type"]: _action(e["action"]) for e in sensitive.get("piiEntitiesConfig", [])},
        regexes=tuple(
            RegexRule(r["name"], _safe_pattern(r["pattern"]), _action(r["action"]))
            for r in sensitive.get("regexesConfig", [])
        ),
        prompt_attack_strength=_strength(raw["promptAttackPolicy"]["inputStrength"]),
    )
