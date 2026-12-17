"""P04 against the real Keycloak: the panel's code + PKCE login, roles, and who can get supplychain/approve.
Needs Keycloak (`make up`, or `docker compose up -d keycloak`)."""

import html
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from supplychain.bff.adapters.keycloak_login import KeycloakLogin, PanelClient
from supplychain.bff.application.login import Login, StepUp
from supplychain.bff.application.model import Persona, Session
from supplychain.bff.application.sessions import Sessions
from supplychain.security.auth.jwks import JwksTokenVerifier
from supplychain.security.auth.model import APPROVE

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1 (needs Keycloak)"
    ),
]
ISSUER = os.environ.get("KEYCLOAK_TEST_ISSUER", "http://localhost:8180/realms/supplychain")
JWKS = f"{ISSUER}/protocol/openid-connect/certs"


def env_value(key: str) -> str:
    for line in (Path(__file__).resolve().parents[2] / ".env").read_text().splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1]
    raise KeyError(key)


def login() -> Login:
    panel = PanelClient("panel", env_value("PANEL_CLIENT_SECRET"), "http://localhost:8000/api/callback")
    idp = KeycloakLogin(httpx.Client(timeout=10), ISSUER, "", panel)
    return Login(idp, JwksTokenVerifier(ISSUER, JWKS, frozenset({"panel"})), Sessions())


class Browser:
    """What the person's browser does. Keycloak's cookies are Secure, which browsers honour on
    http://localhost (a secure context) and httpx doesn't: they are carried by hand."""

    def __init__(self) -> None:
        self.cookies: dict[str, str] = {}

    def _keep(self, response: httpx.Response) -> httpx.Response:
        for c in response.headers.get_list("set-cookie"):
            name, _, value = c.split(";", 1)[0].partition("=")
            self.cookies[name] = value
        return response

    def _header(self) -> dict[str, str]:
        return {"Cookie": "; ".join(f"{k}={v}" for k, v in self.cookies.items())}

    def get(self, url: str) -> httpx.Response:
        with httpx.Client(follow_redirects=False, timeout=10) as c:
            return self._keep(c.get(url, headers=self._header()))

    def post_form(self, url: str, username: str, password: str) -> httpx.Response:
        page = self.get(url)
        action = html.unescape(re.search(r'id="kc-form-login"[^>]*action="([^"]+)"', page.text).group(1))
        with httpx.Client(follow_redirects=False, timeout=10) as c:
            return self._keep(
                c.post(action, data={"username": username, "password": password}, headers=self._header())
            )

    def update_password(self, url: str, new: str) -> httpx.Response:
        """Keycloak's page after a temporary password."""
        page = self.get(url)
        action = html.unescape(
            re.search(r'id="kc-passwd-update-form"[^>]*action="([^"]+)"', page.text).group(1)
        )
        form = {"password-new": new, "password-confirm": new}
        with httpx.Client(follow_redirects=False, timeout=10) as c:
            return self._keep(c.post(action, data=form, headers=self._header()))


def post_form(url: str, username: str, password: str) -> httpx.Response:
    return Browser().post_form(url, username, password)


def code_of(done: httpx.Response, state: str) -> str:
    assert done.status_code == 302, done.text[:300]
    query = parse_qs(urlsplit(done.headers["location"]).query)
    assert query["state"] == [state], query
    return query["code"][0]


def browser_sign_in(flow: Login, username: str, password: str) -> Session:
    """The whole sign-in, following a supervisor's silent step-up for the approve scope."""
    browser = Browser()
    state, url = flow.begin()
    result = flow.complete(state, code_of(browser.post_form(url, username, password), state))
    if isinstance(result, StepUp):
        result = flow.complete(result.state, code_of(browser.get(result.url), result.state))
    assert isinstance(result, Session)
    return result


def principal_of(flow: Login, session: Session):
    return JwksTokenVerifier(ISSUER, JWKS, frozenset({"panel"})).verify(flow.credentials(session).token)


def test_supervisor_signs_in_and_the_session_knows_the_person():
    flow = login()
    session = browser_sign_in(flow, "sergio.supervisor", env_value("DEMO_SUPERVISOR_PASSWORD"))
    assert (session.persona, session.username) == (Persona.SUPERVISOR, "sergio.supervisor")
    principal = principal_of(flow, session)
    assert principal.has(APPROVE)
    assert "supervisor" in principal.roles


def test_analyst_signs_in_as_analyst_and_never_holds_the_approve_scope():
    flow = login()
    session = browser_sign_in(flow, "ana.analista", env_value("DEMO_ANALYST_PASSWORD"))
    assert (session.persona, session.username) == (Persona.ANALYST, "ana.analista")
    assert not principal_of(flow, session).has(APPROVE)


def test_a_wrong_password_never_reaches_the_callback():
    flow = login()
    _, url = flow.begin()
    done = post_form(url, "sergio.supervisor", "wrong")
    assert done.status_code == 200  # the form again, with an error; no code issued
    assert "code=" not in done.headers.get("location", "")


@pytest.mark.parametrize("persona", ["analyst", "supervisor"])
def test_the_agents_persona_clients_cannot_get_the_approve_scope(persona):
    r = httpx.post(
        f"{ISSUER}/protocol/openid-connect/token",
        data={
            "grant_type": "client_credentials",
            "client_id": f"{persona}-client",
            "client_secret": env_value(f"{persona.upper()}_CLIENT_SECRET"),
            "scope": APPROVE,
        },
    )
    if r.status_code == 200:
        assert APPROVE not in r.json().get("scope", "").split()
    else:
        assert r.json()["error"] == "invalid_scope"
