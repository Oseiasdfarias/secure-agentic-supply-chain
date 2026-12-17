"""IdentityProvider on Keycloak: authorization code + PKCE for the ``panel`` client.

The browser is sent to the public issuer; codes and refresh tokens are redeemed on the backchannel (inside
compose, Keycloak's service name). The client secret stays in the BFF."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlencode, urlsplit

import httpx

from supplychain.bff.application.ports import LoginTokens
from supplychain.security.auth.model import APPROVE, Credentials

SCOPE = "openid"
# approve is an optional scope: asked only in a supervisor's step-up, never by a persona client
APPROVE_SCOPE = f"openid {APPROVE}"


@dataclass(frozen=True, slots=True)
class PanelClient:
    """The confidential OIDC client the BFF signs people in with."""

    client_id: str
    secret: str = field(repr=False)
    redirect_uri: str


class KeycloakLogin:
    def __init__(
        self, client: httpx.Client, issuer: str, backchannel_issuer: str, panel: PanelClient
    ) -> None:
        self._client = client
        self._public = f"{issuer.rstrip('/')}/protocol/openid-connect"
        self._token_url = f"{(backchannel_issuer or issuer).rstrip('/')}/protocol/openid-connect/token"
        self._client_id = panel.client_id
        self._secret = panel.secret
        self._redirect = panel.redirect_uri
        parts = urlsplit(panel.redirect_uri)
        self._home = f"{parts.scheme}://{parts.netloc}/"

    def authorize_url(self, state: str, challenge: str, approve: bool = False) -> str:
        query = {
            "response_type": "code",
            "client_id": self._client_id,
            "redirect_uri": self._redirect,
            "scope": APPROVE_SCOPE if approve else SCOPE,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        if approve:
            query["prompt"] = "none"  # the person has just signed in: Keycloak answers without a page
        return f"{self._public}/auth?{urlencode(query)}"

    def exchange(self, code: str, verifier: str) -> LoginTokens:
        return self._token(
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": self._redirect,
            }
        )

    def refresh(self, refresh_token: str) -> LoginTokens:
        return self._token({"grant_type": "refresh_token", "refresh_token": refresh_token})

    def logout_url(self) -> str:
        query = {"client_id": self._client_id, "post_logout_redirect_uri": self._home}
        return f"{self._public}/logout?{urlencode(query)}"

    def _token(self, form: dict[str, str]) -> LoginTokens:
        response = self._client.post(
            self._token_url, data=form | {"client_id": self._client_id, "client_secret": self._secret}
        )
        response.raise_for_status()
        body = response.json()
        return LoginTokens(
            Credentials(body["access_token"]),
            body.get("refresh_token", ""),
            float(body.get("expires_in", 60)),
        )
