"""P04 in the browser's terms: sign-in through Keycloak, the session cookie, the supervisor's decisions."""

from urllib.parse import parse_qs, urlsplit

from bff_fakes import (
    FakeApprovals,
    FakeIdentityProvider,
    FakeOrchestrator,
    FakeTokens,
    FakeVerifier,
    PeopleVerifier,
    vault_with,
)
from fastapi.testclient import TestClient

from supplychain.bff.adapters.http_api import Features, People, Site, build_api
from supplychain.bff.application.approvals import DecideApproval, ListApprovals
from supplychain.bff.application.login import Login
from supplychain.bff.application.sessions import Sessions
from supplychain.bff.application.use_cases import Chat, Reveal

HOSTS = ("localhost", "127.0.0.1", "testserver")


def panel(picker=False):
    vault, _ = vault_with()
    tokens, sessions, gateway = FakeTokens(), Sessions(), FakeApprovals()
    idp = FakeIdentityProvider()
    login = Login(idp, PeopleVerifier(), sessions)
    orchestrator = FakeOrchestrator()
    api = build_api(
        sessions,
        Chat(tokens, orchestrator),
        Reveal(tokens, FakeVerifier(), vault),
        Site("ollama", allowed_hosts=HOSTS, persona_picker=picker),
        Features(people=People(login, ListApprovals(login, gateway), DecideApproval(login, gateway))),
    )
    return TestClient(api, follow_redirects=False), gateway, orchestrator


def sign_in(c, code):
    start = c.get("/api/login")
    assert start.status_code == 302
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    cookie = start.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/api" in cookie
    done = c.get(f"/api/callback?code={code}&state={state}")
    if done.status_code == 302:  # a supervisor's silent step-up for the approve scope
        state = parse_qs(urlsplit(done.headers["location"]).query)["state"][0]
        assert f"login_state={state}" in done.headers["set-cookie"]
        done = c.get(f"/api/callback?code={code}-2&state={state}")
    return done


def test_sign_in_sets_the_session_and_me_tells_who():
    c, _, _ = panel()
    done = sign_in(c, "sergio-code")
    assert (done.status_code, done.headers["location"]) == (303, "/")
    assert "samesite=strict" in done.headers["set-cookie"].lower()
    assert c.get("/api/me").json() == {"username": "sergio.supervisor", "persona": "supervisor"}


def test_the_browser_never_sees_a_token():
    c, _, _ = panel()
    done = sign_in(c, "sergio-code")
    everything = str(done.headers) + done.text + c.get("/api/me").text
    assert "access" not in everything
    assert "refresh" not in everything


def test_callback_without_the_state_cookie_is_refused():
    c, _, _ = panel()
    start = c.get("/api/login")
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    c.cookies.clear()  # a callback the browser didn't start (login CSRF)
    r = c.get(f"/api/callback?code=sergio-code&state={state}")
    assert r.status_code == 400
    assert c.get("/api/me").status_code == 401


def test_a_failed_sign_in_says_nothing_about_why():
    c, _, _ = panel()
    r = sign_in(c, "nobody-code")
    assert (r.status_code, r.json()) == (400, {"detail": "sign-in failed"})


def test_supervisor_approves_once():
    c, _, _ = panel()
    sign_in(c, "sergio-code")
    assert [a["approval_id"] for a in c.get("/api/approvals").json()["approvals"]] == ["a1"]
    ok = c.post("/api/approvals/a1", json={"decision": "approve"})
    assert (ok.status_code, ok.json()["decided_by"]) == (200, "sergio.supervisor")
    assert c.post("/api/approvals/a1", json={"decision": "approve"}).status_code == 409
    assert c.post("/api/approvals/zz", json={"decision": "reject"}).status_code == 404
    assert c.post("/api/approvals/a1", json={"decision": "maybe"}).status_code == 422


def test_analyst_gets_403_and_the_gateway_is_never_called():
    c, gateway, _ = panel()
    sign_in(c, "ana-code")
    assert c.get("/api/approvals").status_code == 403
    assert c.post("/api/approvals/a1", json={"decision": "approve"}).status_code == 403
    assert gateway.calls == []


def test_no_session_is_401():
    c, gateway, _ = panel()
    assert c.get("/api/approvals").status_code == 401
    assert c.post("/api/approvals/a1", json={"decision": "approve"}).status_code == 401
    assert gateway.calls == []


def test_chat_after_sign_in_runs_as_the_persona_of_the_role():
    c, _, orchestrator = panel()
    sign_in(c, "sergio-code")
    assert c.post("/api/chat", json={"prompt": "oi"}).status_code == 200
    assert orchestrator.calls[-1][1] == "supervisor-token"  # the persona's machine token, not the person's


def test_logout_ends_the_session_and_points_to_keycloak():
    c, _, _ = panel()
    sign_in(c, "sergio-code")
    out = c.post("/api/logout")
    assert out.json() == {"logout_url": "http://idp/logout"}
    assert c.get("/api/me").status_code == 401


def test_the_persona_picker_is_off_unless_enabled():
    c, _, _ = panel()
    assert c.post("/api/sessions", json={"persona": "supervisor"}).status_code == 404
    c, _, _ = panel(picker=True)
    assert c.post("/api/sessions", json={"persona": "supervisor"}).status_code == 200
    assert c.get("/api/approvals").status_code == 403  # picked, not signed in: no person to decide


def test_config_tells_the_panel_whether_to_show_the_login():
    c, _, _ = panel()
    assert c.get("/api/config").json()["login"] is True
