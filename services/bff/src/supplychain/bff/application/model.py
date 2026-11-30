"""The panel's personas: each is an OAuth2 client (machine-to-machine) of the lab's Cognito / our Keycloak."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Persona(StrEnum):
    ANALYST = "analyst"  # supplychain/read
    SUPERVISOR = "supervisor"  # supplychain/read + supplychain/write

    @property
    def client_id(self) -> str:
        return f"{self.value}-client"


@dataclass(frozen=True, slots=True)
class Session:
    id: str  # unguessable, server-generated: it is also the AgentCore session id (short-term memory)
    persona: Persona
