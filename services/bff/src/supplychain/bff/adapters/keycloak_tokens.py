"""TokenProvider on Keycloak: OAuth2 client credentials per persona, cached until shortly before expiry.
The client secrets live here, in the BFF, and never reach the browser."""

from __future__ import annotations

import threading
import time
from collections.abc import Mapping

import httpx

from supplychain.bff.application.model import Persona
from supplychain.security.auth.model import Credentials

# A token handed to a request must outlive it: the orchestrator's budget allows 300 s, and the agent sends the
# same token to the gateway on every tool call of the loop. Reused only while more than this remains.
MIN_VALIDITY_SECONDS = 330


class KeycloakTokens:
    def __init__(self, client: httpx.Client, issuer: str, secrets: Mapping[str, str]) -> None:
        self._client = client
        self._token_url = f"{issuer.rstrip('/')}/protocol/openid-connect/token"
        self._secrets = dict(secrets)
        self._cache: dict[Persona, tuple[Credentials, float]] = {}
        self._lock = threading.Lock()

    def credentials(self, persona: Persona) -> Credentials:
        with self._lock:
            cached = self._cache.get(persona)
            if cached and cached[1] > time.monotonic():
                return cached[0]
            response = self._client.post(
                self._token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": persona.client_id,
                    "client_secret": self._secrets[persona.value],
                },
            )
            response.raise_for_status()
            body = response.json()
            credentials = Credentials(body["access_token"])
            expires = time.monotonic() + max(0, int(body.get("expires_in", 60)) - MIN_VALIDITY_SECONDS)
            self._cache[persona] = (credentials, expires)
            return credentials
