"""Who uses the panel. An operator's persona is also the OAuth2 machine client the agent runs with."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Persona(StrEnum):
    ANALYST = "analyst"  # supplychain/read
    SUPERVISOR = "supervisor"  # supplychain/read + supplychain/write
    ADMIN = "admin"  # manages the operators and nothing else: no machine client, so no agent and no data

    @property
    def operates(self) -> bool:
        return self is not Persona.ADMIN

    @property
    def client_id(self) -> str:
        return f"{self.value}-client"


@dataclass(frozen=True, slots=True)
class Session:
    id: str  # unguessable, server-generated; lives only in the browser's HttpOnly cookie
    persona: Persona
    agent_session_id: str  # a second random value for the AgentCore session (logged by the agent runtime)
    username: str = ""  # the signed-in person (P04 login); empty for a dev persona-picker session
