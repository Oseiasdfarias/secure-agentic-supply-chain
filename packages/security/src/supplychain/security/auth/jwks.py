"""JWT verification against a JWKS endpoint (Keycloak locally; Cognito on AWS uses the same checks).

Client-credentials tokens have no meaningful ``aud`` (as with Cognito M2M in the lab), so the
client is checked against an allow-list instead: ``azp`` (Keycloak) or ``client_id`` (Cognito).
Only access tokens are accepted: ``typ: Bearer`` (Keycloak) or ``token_use: access`` (Cognito).

This is synchronous and may wait on the network: async callers must run it off the event loop.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import jwt

from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.model import Principal

ALGORITHM = "RS256"


@dataclass(frozen=True, slots=True)
class JwksOptions:
    """Tuning knobs. ``leeway``: clock skew tolerated (s); ``timeout``: JWKS fetch (s);
    ``jwks_cache_seconds``: how long the JWKS document is reused (also the key-revocation window)."""

    leeway: int = 30
    timeout: float = 5.0
    jwks_cache_seconds: int = 300


class JwksTokenVerifier:
    def __init__(
        self, issuer: str, jwks_url: str, allowed_clients: frozenset[str], options: JwksOptions | None = None
    ) -> None:
        opts = options or JwksOptions()
        self._issuer = issuer
        self._allowed = allowed_clients
        self._leeway = opts.leeway
        # Only the whole JWKS document is cached, never individual keys:
        # a key removed from the realm stops being trusted once that cache expires.
        self._jwks = jwt.PyJWKClient(
            jwks_url,
            cache_keys=False,
            cache_jwk_set=True,
            lifespan=opts.jwks_cache_seconds,
            timeout=int(max(1, opts.timeout)),
        )

    def verify(self, token: str) -> Principal:
        try:
            _precheck(token)  # cheap, offline: junk never triggers a JWKS fetch
            key = self._jwks.get_signing_key_from_jwt(token).key
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=[ALGORITHM],
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": ["exp", "iss"], "verify_aud": False},
            )
        except jwt.PyJWTError as e:
            raise InvalidTokenError from e
        if not _is_access_token(claims):
            raise InvalidTokenError
        client = claims.get("azp") or claims.get("client_id")
        if not isinstance(client, str) or client not in self._allowed:
            raise InvalidTokenError
        subject = claims.get("preferred_username")
        return Principal(
            client,
            frozenset(_scopes(claims)),
            subject if isinstance(subject, str) else "",
            frozenset(_roles(claims)),
        )


def _precheck(token: str) -> None:
    header = jwt.get_unverified_header(token)
    if header.get("alg") != ALGORITHM or not isinstance(header.get("kid"), str):
        raise InvalidTokenError


def _is_access_token(claims: dict[str, Any]) -> bool:
    return claims.get("typ") == "Bearer" or claims.get("token_use") == "access"


def _scopes(claims: dict[str, Any]) -> list[str]:
    raw = claims.get("scope", claims.get("scp", ""))
    if isinstance(raw, str):
        return raw.split()
    if isinstance(raw, list):
        return [s for s in raw if isinstance(s, str)]
    return []


def _roles(claims: dict[str, Any]) -> list[str]:
    access = claims.get("realm_access")
    raw = access.get("roles", []) if isinstance(access, dict) else []
    return [r for r in raw if isinstance(r, str)] if isinstance(raw, list) else []
