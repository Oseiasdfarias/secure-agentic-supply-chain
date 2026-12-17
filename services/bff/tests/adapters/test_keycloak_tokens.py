"""The BFF's persona token cache: a token is handed to a request only if it outlives that request."""

import httpx

from supplychain.bff.adapters.keycloak_tokens import MIN_VALIDITY_SECONDS, KeycloakTokens
from supplychain.bff.application.model import Persona


def tokens(expires_in: int) -> tuple[KeycloakTokens, list[int]]:
    calls: list[int] = []

    def issue(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json={"access_token": f"t{len(calls)}", "expires_in": expires_in})

    client = httpx.Client(transport=httpx.MockTransport(issue))
    return KeycloakTokens(client, "http://kc/realms/r", {p.value: "s" for p in Persona}), calls


def test_a_long_lived_token_is_reused():
    cache, calls = tokens(expires_in=MIN_VALIDITY_SECONDS * 3)
    persona = next(iter(Persona))
    assert cache.credentials(persona) == cache.credentials(persona)
    assert len(calls) == 1


def test_a_token_that_could_expire_during_a_request_is_never_reused():
    cache, calls = tokens(expires_in=300)  # the realm default: shorter than the request budget plus margin
    persona = next(iter(Persona))
    cache.credentials(persona)
    cache.credentials(persona)
    assert len(calls) == 2
