"""Data classification policy: what to do with each type of personal data (data, not if-statements)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from supplychain.security.pii.model import PiiType


class Action(StrEnum):
    PSEUDONYMIZE = "pseudonymize"  # replace with a reversible, actor-scoped token
    MASK = "mask"  # replace with <TYPE>, irreversible
    BLOCK = "block"  # refuse the whole text
    ALLOW = "allow"  # keep as is


@dataclass(frozen=True, slots=True)
class DataPolicy:
    actions: Mapping[PiiType, Action] = field(default_factory=dict)

    def action_for(self, kind: PiiType) -> Action:
        return self.actions.get(kind, Action.PSEUDONYMIZE)
