"""Orchestrator over its AgentCore Runtime HTTP contract (POST /invocations), with the session header."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import httpx

from supplychain.bff.application.ports import Asker
from supplychain.security.auth.model import Credentials
from supplychain.security.auth.person import PERSON_HEADER, PersonAssertions

SESSION_HEADER = "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id"


class HttpOrchestrator:
    def __init__(self, client: httpx.Client, people: PersonAssertions) -> None:
        self._client = client
        self._people = people

    def _headers(self, asker: Asker, session_id: str = "") -> dict[str, str]:
        headers = asker.credentials.as_header()
        if session_id:
            headers[SESSION_HEADER] = session_id
        if asker.person:
            headers[PERSON_HEADER] = self._people.issue(asker.person, asker.client_id)
        return headers

    def ask(self, prompt: str, asker: Asker, session_id: str) -> dict[str, Any]:
        response = self._client.post(
            "/invocations",
            json={"prompt": prompt},
            headers=self._headers(asker, session_id),
        )
        response.raise_for_status()
        body: dict[str, Any] = response.json()
        return body

    def ask_stream(self, prompt: str, asker: Asker, session_id: str) -> Iterator[dict[str, Any]]:
        with self._client.stream(
            "POST",
            "/invocations",
            json={"prompt": prompt, "stream": True},
            headers=self._headers(asker, session_id),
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

    def conversations(self, asker: Asker, request: dict[str, str]) -> dict[str, Any]:
        response = self._client.post(
            "/invocations", json={"conversations": request}, headers=self._headers(asker)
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
