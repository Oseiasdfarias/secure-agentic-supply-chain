import pytest
from bff_fakes import FakeApprovals, FakeIdentityProvider, PeopleVerifier

from supplychain.bff.application.approvals import DecideApproval, ListApprovals
from supplychain.bff.application.errors import (
    AlreadyDecidedError,
    ApprovalForbiddenError,
    LoginFailedError,
)
from supplychain.bff.application.login import Login
from supplychain.bff.application.model import Persona
from supplychain.bff.application.sessions import Sessions


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def make():
    clock = Clock()
    idp = FakeIdentityProvider()
    sessions = Sessions(clock=clock)
    login = Login(idp, PeopleVerifier(), sessions, clock=clock)
    return login, idp, sessions, clock


def sign_in(login, code):
    state, _ = login.begin()
    return login.complete(state, code)


def test_begin_uses_pkce_s256_and_an_unguessable_state():
    login, idp, _, _ = make()
    state, url = login.begin()
    assert len(state) >= 32
    assert state in url
    assert len(idp.challenges[state]) == 43  # base64url(sha256) without padding


def test_the_role_decides_the_persona_and_the_session_knows_the_person():
    login, _, _, _ = make()
    sergio = sign_in(login, "sergio-code")
    assert (sergio.persona, sergio.username) == (Persona.SUPERVISOR, "sergio.supervisor")
    ana = sign_in(login, "ana-code")
    assert (ana.persona, ana.username) == (Persona.ANALYST, "ana.analista")


def test_a_person_without_a_known_role_is_refused():
    login, _, _, _ = make()
    with pytest.raises(LoginFailedError):
        sign_in(login, "nobody-code")


@pytest.mark.parametrize("state", ["forged", ""])
def test_an_unknown_state_is_refused(state):
    login, _, _, _ = make()
    login.begin()
    with pytest.raises(LoginFailedError):
        login.complete(state, "sergio-code")


def test_a_state_works_once_and_expires():
    login, _, _, clock = make()
    state, _ = login.begin()
    login.complete(state, "sergio-code")
    with pytest.raises(LoginFailedError):
        login.complete(state, "ana-code")
    late, _ = login.begin()
    clock.now += 601
    with pytest.raises(LoginFailedError):
        login.complete(late, "ana-code")


def test_a_bad_code_is_refused():
    login, _, _, _ = make()
    state, _ = login.begin()
    with pytest.raises(LoginFailedError):
        login.complete(state, "stolen-code")


def test_the_persons_token_is_refreshed_near_expiry():
    login, idp, _, clock = make()
    session = sign_in(login, "sergio-code")
    assert login.credentials(session).token == "sergio-access"
    assert idp.refreshed == []
    clock.now += 290  # within the 30 s early-refresh margin
    assert login.credentials(session).token == "sergio-access"
    assert idp.refreshed == ["sergio-refresh"]


def test_logout_forgets_the_session():
    login, _, sessions, _ = make()
    session = sign_in(login, "sergio-code")
    assert login.logout(session.id) == "http://idp/logout"
    assert sessions.get(session.id) is None


def test_supervisor_lists_and_decides_with_their_own_token():
    login, _, _, _ = make()
    gateway = FakeApprovals()
    session = sign_in(login, "sergio-code")
    assert [a["approval_id"] for a in ListApprovals(login, gateway)(session)] == ["a1"]
    decided = DecideApproval(login, gateway)(session, "a1", "approve")
    assert decided["decided_by"] == "sergio.supervisor"
    assert gateway.calls[-1] == ("decide", "sergio-access", "a1", "approve")
    with pytest.raises(AlreadyDecidedError):
        DecideApproval(login, gateway)(session, "a1", "approve")


def test_an_analyst_never_reaches_the_gateway():
    login, _, _, _ = make()
    gateway = FakeApprovals()
    ana = sign_in(login, "ana-code")
    with pytest.raises(ApprovalForbiddenError):
        ListApprovals(login, gateway)(ana)
    with pytest.raises(ApprovalForbiddenError):
        DecideApproval(login, gateway)(ana, "a1", "approve")
    assert gateway.calls == []


def test_a_persona_picker_session_has_no_person_and_cannot_approve():
    login, _, sessions, _ = make()
    gateway = FakeApprovals()
    picked = sessions.start(Persona.SUPERVISOR)
    with pytest.raises(ApprovalForbiddenError):
        DecideApproval(login, gateway)(picked, "a1", "approve")
    assert gateway.calls == []


@pytest.mark.parametrize("decision", ["yes", "APPROVE", ""])
def test_only_approve_or_reject(decision):
    login, _, _, _ = make()
    gateway = FakeApprovals()
    session = sign_in(login, "sergio-code")
    with pytest.raises(ValueError, match="decision"):
        DecideApproval(login, gateway)(session, "a1", decision)
    assert gateway.calls == []


def test_tokens_of_expired_sessions_are_dropped_at_the_next_sign_in():
    from supplychain.bff.application.errors import LoginExpiredError
    from supplychain.bff.application.sessions import SESSION_TTL_SECONDS

    login, _, _, clock = make()
    old = sign_in(login, "sergio-code")
    clock.now += SESSION_TTL_SECONDS + 1  # the session is gone; its refresh token must not linger
    sign_in(login, "ana-code")
    with pytest.raises(LoginExpiredError):
        login.credentials(old)
