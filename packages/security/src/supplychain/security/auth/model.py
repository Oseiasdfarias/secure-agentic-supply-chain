"""Who is calling and with which rights."""

from __future__ import annotations

from dataclasses import dataclass

READ = "supplychain/read"
WRITE = "supplychain/write"


@dataclass(frozen=True, slots=True)
class Principal:
    """An authenticated OAuth2 client (machine-to-machine) and its granted scopes."""

    client_id: str
    scopes: frozenset[str]

    def has(self, scope: str) -> bool:
        return scope in self.scopes


@dataclass(frozen=True, slots=True, repr=False)
class Credentials:
    """A verified bearer token, kept only to forward it to the next hop. Never printed."""

    token: str

    def as_header(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def __repr__(self) -> str:
        return "Credentials(***)"

    __str__ = __repr__
