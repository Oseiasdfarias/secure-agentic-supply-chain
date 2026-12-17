"""Who is calling and with which rights."""

from __future__ import annotations

from dataclasses import dataclass

READ = "supplychain/read"
WRITE = "supplychain/write"
APPROVE = "supplychain/approve"  # a human decides a pending write (P04); never in a token the agent carries
SUPERVISOR_ROLE = "supervisor"


@dataclass(frozen=True, slots=True)
class Principal:
    """An authenticated OAuth2 client and its scopes; for a person's token, also who and their roles."""

    client_id: str
    scopes: frozenset[str]
    subject: str = ""  # the person (preferred_username); empty for machine-to-machine tokens
    roles: frozenset[str] = frozenset()  # realm roles of that person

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
