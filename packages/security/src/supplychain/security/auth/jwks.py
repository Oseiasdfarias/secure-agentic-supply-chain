"""JWT verification against a JWKS endpoint (Keycloak locally; Cognito on AWS uses the same checks).

Client-credentials tokens have no meaningful ``aud`` (as with Cognito M2M in the lab), so the
client is checked against an allow-list instead: ``azp`` (Keycloak) or ``client_id`` (Cognito).
"""

from __future__ import annotations

from typing import Any

import jwt

from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.model import Principal

ALGORITHMS = ["RS256"]


class JwksTokenVerifier:
    def __init__(
        self,
        issuer: str,
        jwks_url: str,
        allowed_clients: frozenset[str],
        leeway: int = 30,
        timeout: float = 5.0,
    ) -> None:
        self._issuer = issuer
        self._allowed = allowed_clients
        self._leeway = leeway
        self._jwks = jwt.PyJWKClient(jwks_url, cache_keys=True, timeout=int(max(1, timeout)))

    def verify(self, token: str) -> Principal:
        try:
            key = self._jwks.get_signing_key_from_jwt(token).key
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=ALGORITHMS,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": ["exp", "iss"], "verify_aud": False},
            )
        except jwt.PyJWTError as e:
            raise InvalidTokenError from e
        client = claims.get("azp") or claims.get("client_id")
        if not isinstance(client, str) or client not in self._allowed:
            raise InvalidTokenError
        return Principal(client, frozenset(_scopes(claims)))


def _scopes(claims: dict[str, Any]) -> list[str]:
    raw = claims.get("scope", claims.get("scp", ""))
    if isinstance(raw, str):
        return raw.split()
    if isinstance(raw, list):
        return [s for s in raw if isinstance(s, str)]
    return []
