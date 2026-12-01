"""Orchestrator over its AgentCore Runtime HTTP contract (POST /invocations), with the session header."""

from __future__ import annotations

from typing import Any

import httpx

from supplychain.security.auth.model import Credentials

SESSION_HEADER = "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id"


class HttpOrchestrator:
    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def ask(self, prompt: str, credentials: Credentials, session_id: str) -> dict[str, Any]:
        response = self._client.post(
            "/invocations",
            json={"prompt": prompt},
            headers={**credentials.as_header(), SESSION_HEADER: session_id},
        )
        response.raise_for_status()
        body: dict[str, Any] = response.json()
        return body

    def purge_memory(self, credentials: Credentials, actor: str, token: str, session_id: str) -> int:
        response = self._client.post(
            "/invocations",
            json={"purge": {"actor": actor, "token": token}},
            headers={**credentials.as_header(), SESSION_HEADER: session_id},
        )
        response.raise_for_status()
        purged = response.json().get("purged")
        if not isinstance(purged, int):  # an {"error": …} answer: the memory was NOT cleaned
            raise RuntimeError("memory purge refused")
        return purged
