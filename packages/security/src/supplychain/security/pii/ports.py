"""Ports of the PII layer. Detectors: Presidio (real), fakes (tests). Vaults: Valkey (real), in-memory."""

from __future__ import annotations

from typing import Protocol

from supplychain.security.pii.model import Finding, PiiType


class PiiDetector(Protocol):
    def detect(self, text: str) -> list[Finding]:
        """Spans of personal data in ``text`` (may overlap; the service resolves overlaps)."""
        ...


class PseudonymVault(Protocol):
    def tokenize(self, actor: str, kind: PiiType, value: str) -> str:
        """The actor's token for ``value`` (the same value always gets the same token)."""
        ...

    def resolve(self, actor: str, token: str) -> str | None:
        """The real value behind the actor's ``token``, or None if unknown, expired or foreign."""
        ...

    def epoch(self) -> str:
        """An id of the vault's data: a different one means it was emptied and its numbering restarted."""
        ...


class PseudonymEraser(Protocol):
    def lookup(self, actor: str, kind: PiiType, value: str) -> str | None:
        """The actor's token for ``value`` without creating one, or None. Lets the caller clean the copies
        of the token (memory) *before* the mapping is deleted, so a failed cleanup can be retried."""
        ...

    def erase(self, actor: str, kind: PiiType, value: str) -> bool:
        """Unlink ``value`` from the actor's token (LGPD Art. 18, VI): the token resolves to nothing from now
        on and its number is never given out again. False if the actor had no token for it."""
        ...
