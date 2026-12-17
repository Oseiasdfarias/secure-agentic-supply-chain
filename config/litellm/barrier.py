"""The LiteLLM proxy's second barrier (P11, ADR 0021): no model outside the local prefix may receive a
conversation that carries a confidential pseudonym. Pure Python (no litellm import), so the project's tests
check it directly; ``callbacks.py`` wires it into the proxy. It reads the same policy file as the
orchestrator, and it does not trust the orchestrator's choice: it looks at the messages itself."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import yaml


def load(path: Path) -> tuple[frozenset[str], str]:
    routing = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("routing") or {}
    return frozenset(routing.get("confidential") or []), str(routing.get("local_prefix", "local-"))


def _texts(messages: Iterable[Mapping[str, Any]]) -> Iterable[str]:
    for message in messages:
        content = message.get("content")
        if isinstance(content, str):
            yield content
        elif isinstance(content, list):  # OpenAI content parts
            yield from (str(part.get("text", "")) for part in content if isinstance(part, Mapping))
        for call in message.get("tool_calls") or []:  # arguments the model passed to tools
            yield str((call.get("function") or {}).get("arguments", ""))


def refusal(
    model: str, messages: Iterable[Mapping[str, Any]], confidential: frozenset[str], prefix: str
) -> str:
    """Why this call must not run, or "" if it may."""
    if model.startswith(prefix) or not confidential:
        return ""
    token = re.compile(r"<(" + "|".join(sorted(confidential)) + r")_[0-9]+>")
    kinds = sorted({m.group(1) for text in _texts(messages) for m in token.finditer(text)})
    return f"model {model} may not receive confidential data ({', '.join(kinds)})" if kinds else ""
