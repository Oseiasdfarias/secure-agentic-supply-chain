"""Adapter: load the data classification policy from YAML (policy/data-classification.yaml)."""

from __future__ import annotations

from pathlib import Path

import yaml

from supplychain.security.pii.model import PiiType
from supplychain.security.pii.policy import Action, DataPolicy


def load_policy(path: Path) -> DataPolicy:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    actions: dict[PiiType, Action] = {}
    for name, action in (raw.get("entities") or {}).items():
        try:
            kind = PiiType(name)
        except ValueError as e:
            raise ValueError(f"unknown PII type in policy: {name}") from e
        actions[kind] = Action(action)
    return DataPolicy(actions)
