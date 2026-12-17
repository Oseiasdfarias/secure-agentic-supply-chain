"""Model routing by data classification (P11, ADR 0021).

A conversation whose text carries a pseudonym of a confidential type (``<CPF_1>``, ``<PERSON_2>``…) may only
reach a model whose alias marks it as local. The model is chosen by configuration and by this policy, never
by the text: a prompt that asks for another model is just text. The LiteLLM proxy checks the same rule again.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import yaml

from supplychain.security.pii.model import TOKEN, PiiType


@dataclass(frozen=True, slots=True)
class Route:
    model: str
    rerouted: bool = False
    reason: str = ""  # the data types that forced the route, never values


@dataclass(frozen=True, slots=True)
class ModelRoutingPolicy:
    confidential: frozenset[PiiType]
    local_prefix: str = "local-"
    local_default: str = "local-small"

    def confidential_in(self, texts: Iterable[str]) -> list[PiiType]:
        found = {PiiType(m.group(1)) for text in texts for m in TOKEN.finditer(text)}
        return sorted(found & self.confidential)

    def route(self, requested: str, texts: Iterable[str]) -> Route:
        """``texts``: everything the model would see (prompt, history, notes), already pseudonymized."""
        if requested.startswith(self.local_prefix):
            return Route(requested)
        kinds = self.confidential_in(texts)
        if not kinds:
            return Route(requested)
        return Route(self.local_default, True, "confidential data: " + ", ".join(k.value for k in kinds))


def load_routing(path: Path) -> ModelRoutingPolicy:
    raw = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("routing") or {}
    kinds: set[PiiType] = set()
    for name in raw.get("confidential") or []:
        try:
            kinds.add(PiiType(name))
        except ValueError as e:
            raise ValueError(f"unknown PII type in routing policy: {name}") from e
    return ModelRoutingPolicy(
        frozenset(kinds), raw.get("local_prefix", "local-"), raw.get("local_default", "local-small")
    )
