"""Orchestrator over its AgentCore Runtime HTTP contract (POST /invocations), with the session header."""

from __future__ import annotations

import json
from collections.abc import Iterator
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

    def ask_stream(self, prompt: str, credentials: Credentials, session_id: str) -> Iterator[dict[str, Any]]:
        with self._client.stream(
            "POST",
            "/invocations",
            json={"prompt": prompt, "stream": True},
            headers={**credentials.as_header(), SESSION_HEADER: session_id},
        ) as response:
            response.raise_for_status()
            if not response.headers.get("content-type", "").startswith("text/event-stream"):
                response.read()  # a refusal before the stream started: a plain JSON object
                yield {"type": "final", **response.json()}
                return
            for line in response.iter_lines():
                if line.startswith("data: "):
                    event = json.loads(line[6:])
                    if isinstance(event, dict):
                        yield event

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
