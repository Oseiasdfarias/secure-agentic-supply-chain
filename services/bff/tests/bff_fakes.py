from urllib.parse import parse_qs, urlsplit

from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.model import READ, WRITE, Credentials, Principal
from supplychain.security.pii.model import PiiType
from supplychain.security.pii.vaults import InMemoryVault

HOSTS = ("localhost", "127.0.0.1", "testserver")
PRINCIPALS = {
    "analyst-token": Principal("analyst-client", frozenset({READ})),
    "supervisor-token": Principal("supervisor-client", frozenset({READ, WRITE})),
}


class FakeTokens:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def credentials(self, persona):
        self.asked.append(persona.value)
        return Credentials(f"{persona.value}-token")


class FakeVerifier:
    def verify(self, token):
        if token not in PRINCIPALS:
            raise InvalidTokenError
        return PRINCIPALS[token]


class FakeOrchestrator:
    def __init__(self, reply=None, error=None, purge_error=None, purge_count=2) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.purges: list[tuple[str, str, str]] = []
        self.purge_error, self.purge_count = purge_error, purge_count
        self.reply = reply or {
            "result": "Pedido de <PERSON_1>",
            "trace": [{"layer": "pii", "action": "pseudonymized", "detail": "PERSON x1"}],
        }
        self.error = error
        self.people: list[str] = []  # who each question was for
        self.saved: dict[str, dict[str, dict]] = {}  # person -> conversation id -> {title, messages}
        self.stream: list[dict] | None = None  # the events ask_stream yields (default: from reply)

    def _asked(self, prompt, asker, session_id):
        self.calls.append((prompt, asker.credentials.token, session_id))
        self.people.append(asker.person)

    def ask(self, prompt, asker, session_id):
        self._asked(prompt, asker, session_id)
        if self.error:
            raise self.error
        return self.reply

    def ask_stream(self, prompt, asker, session_id):
        self._asked(prompt, asker, session_id)
        if self.error and self.stream is None:
            raise self.error
        events = self.stream or [
            {"type": "status", "stage": "thinking"},
            *({"type": "trace", **e} for e in self.reply.get("trace", [])),
            {"type": "final", **self.reply},
        ]
        yield from events
        if self.error:  # the connection drops after the given events
            raise self.error

    def conversations(self, asker, request):
        if self.error:
            raise self.error
        mine = self.saved.get(asker.person, {})
        if request["op"] == "list":
            return {"conversations": [{"id": k, "title": v["title"]} for k, v in mine.items()]}
        if request["id"] not in mine:
            return {"error": "conversation not found"}
        if request["op"] == "read":
            return {"messages": mine[request["id"]]["messages"]}
        if request["op"] == "rename":
            mine[request["id"]]["title"] = request["title"]
            return {"title": request["title"]}
        del mine[request["id"]]
        return {"deleted": True}

    def purge_memory(self, credentials, actor, token, session_id):
        self.purges.append((credentials.token, actor, token))
        if self.purge_error:
            raise self.purge_error
        return self.purge_count


def vault_with(actor="supervisor-client", value="Júlia Vieira"):
    vault = InMemoryVault()
    token = vault.tokenize(actor, PiiType.PERSON, value)
    return vault, token


# --- P04: login (OIDC code + PKCE) and approvals -----------------------------------------------------------
PEOPLE = {
    "sergio-access": Principal(
        "panel", frozenset({"supplychain/approve"}), "sergio.supervisor", frozenset({"supervisor"})
    ),
    "ana-access": Principal(
        "panel", frozenset({"supplychain/approve"}), "ana.analista", frozenset({"analyst"})
    ),
    "alice-access": Principal("panel", frozenset(), "alice.admin", frozenset({"admin"})),
    "alice-openid": Principal("panel", frozenset(), "alice.admin", frozenset({"admin", "supervisor"})),
    "odd-openid": Principal("panel", frozenset(), "a/b", frozenset({"analyst"})),
    "nobody-access": Principal("panel", frozenset(), "nobody", frozenset()),
    # tokens of the plain sign-in hop: no approve scope
    "sergio-openid": Principal("panel", frozenset(), "sergio.supervisor", frozenset({"supervisor"})),
    "ana-openid": Principal("panel", frozenset(), "ana.analista", frozenset({"analyst"})),
    "nobody-openid": Principal("panel", frozenset(), "nobody", frozenset()),
}


class FakeIdentityProvider:
    """Keycloak's authorization-code endpoints: ``codes`` maps a code to (person, expected PKCE verifier)."""

    def __init__(self) -> None:
        from supplychain.bff.application.ports import LoginTokens

        self._tokens = LoginTokens
        self.codes = {
            "sergio-code": "sergio",
            "sergio-code-2": "sergio",  # the supervisor's silent step-up
            "ana-code": "ana",
            "ana-code-2": "ana",
            "nobody-code": "nobody",
            "alice-code": "alice",
            "odd-code": "odd",
        }
        self.challenges: dict[str, str] = {}
        self.approve: dict[str, bool] = {}  # state -> asked for the approve scope
        self.refreshed: list[str] = []
        self.lifetime = 300.0

    def authorize_url(self, state, challenge, approve=False):
        self.challenges[state] = challenge
        self.approve[state] = approve
        return f"http://idp/auth?state={state}&code_challenge={challenge}"

    def exchange(self, code, verifier):
        import base64
        import hashlib

        if code not in self.codes:
            raise ValueError("invalid_grant")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        state = next((s for s, c in self.challenges.items() if c == challenge), None)
        if state is None:
            raise ValueError("PKCE mismatch")
        who = self.codes.pop(code)  # a code is single use
        kind = "access" if self.approve[state] else "openid"
        return self._tokens(Credentials(f"{who}-{kind}"), f"{who}-refresh", self.lifetime)

    def refresh(self, refresh_token):
        self.refreshed.append(refresh_token)
        who = refresh_token.removesuffix("-refresh")
        return self._tokens(Credentials(f"{who}-access"), refresh_token, self.lifetime)

    def logout_url(self):
        return "http://idp/logout"


class PeopleVerifier:
    def verify(self, token):
        if token not in PEOPLE:
            raise InvalidTokenError
        return PEOPLE[token]


class FakeApprovals:
    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.items = [{"approval_id": "a1", "status": "pending_approval", "sku": "SKU-0013", "qty": 50}]
        self.decided: set[str] = set()

    def pending(self, credentials):
        self.calls.append(("pending", credentials.token))
        return [i for i in self.items if i["approval_id"] not in self.decided]

    def decide(self, credentials, approval_id, decision):
        from supplychain.bff.application.errors import AlreadyDecidedError, NotFoundError

        self.calls.append(("decide", credentials.token, approval_id, decision))
        if approval_id not in {i["approval_id"] for i in self.items}:
            raise NotFoundError
        if approval_id in self.decided:
            raise AlreadyDecidedError
        self.decided.add(approval_id)
        return {"approval_id": approval_id, "decision": decision, "decided_by": "sergio.supervisor"}


# --- ADR 0026: operators' accounts -------------------------------------------------------------------------
class FakeDirectory:
    """The identity provider's accounts in memory, recording passwords set and people signed out."""

    def __init__(self) -> None:
        from supplychain.bff.application.ports import Person

        self.accounts = {
            i: Person(i, username, "First", "Last", role, True, "2026-12-17T00:00:00+00:00")
            for i, username, role in (
                ("1", "sergio.supervisor", "supervisor"),
                ("2", "ana.analista", "analyst"),
                ("3", "alice.admin", "admin"),
            )
        }
        self.passwords: dict[str, str] = {}
        self.signed_out: list[str] = []

    def people(self):
        return list(self.accounts.values())

    def get(self, person_id):
        from supplychain.bff.application.errors import NotFoundError

        if person_id not in self.accounts:
            raise NotFoundError
        return self.accounts[person_id]

    def create(self, person, temporary_password):
        from dataclasses import replace

        from supplychain.bff.application.errors import UsernameTakenError

        if person.username in {p.username for p in self.accounts.values()}:
            raise UsernameTakenError
        new = replace(person, id=str(len(self.accounts) + 1))
        self.accounts[new.id] = new
        self.passwords[new.id] = temporary_password
        return new

    def _change(self, person_id, **fields):
        from dataclasses import replace

        self.accounts[person_id] = replace(self.get(person_id), **fields)

    def set_role(self, person_id, role):
        self._change(person_id, role=role)

    def set_enabled(self, person_id, enabled):
        self._change(person_id, enabled=enabled)

    def set_temporary_password(self, person_id, password):
        self.get(person_id)
        self.passwords[person_id] = password

    def sign_out(self, person_id):
        self.signed_out.append(person_id)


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
