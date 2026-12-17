"""Sign-in of a person: OIDC authorization code with PKCE (S256), run entirely by the BFF.

The browser only ever sees a redirect and, at the end, the usual HttpOnly session cookie. The person's tokens
stay here and are used for one thing only: the gateway's approval routes. The agent keeps running with the
persona's machine token chosen by the person's realm role, so it never holds a person's token
(token exchange, on-behalf-of, is the production path: ADR 0018).

Everyone signs in with ``openid`` only. A supervisor then takes one silent hop more (``prompt=none``) for
the ``supplychain/approve`` scope, so an analyst's token never carries it, whatever the gateway checks."""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from supplychain.bff.application.errors import (
    IdentityUnavailableError,
    LoginExpiredError,
    LoginFailedError,
)
from supplychain.bff.application.model import Persona, Session
from supplychain.bff.application.ports import IdentityProvider, LoginTokens
from supplychain.bff.application.sessions import Sessions
from supplychain.security.auth.model import Credentials
from supplychain.security.auth.person import PERSON
from supplychain.security.auth.ports import TokenVerifier

audit = logging.getLogger("supplychain.audit")
STATE_TTL_SECONDS = 600
EARLY_REFRESH_SECONDS = 30
MAX_PENDING_LOGINS = 1_000
# An account with both admin and an operator's role only manages people: the duties stay separate
ROLE_TO_PERSONA = {"admin": Persona.ADMIN, "supervisor": Persona.SUPERVISOR, "analyst": Persona.ANALYST}


@dataclass(frozen=True, slots=True)
class StepUp:
    """Sign-in is not over: send the browser to ``url`` (a supervisor's silent hop for the approve scope)."""

    state: str
    url: str


def challenge_of(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


class Login:
    def __init__(
        self,
        idp: IdentityProvider,
        verifier: TokenVerifier,
        sessions: Sessions,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._idp = idp
        self._verifier = verifier
        self._sessions = sessions
        self._clock = clock
        self._pending: dict[str, tuple[str, float, bool]] = {}  # state -> (verifier, expiry, step-up)
        self._tokens: dict[str, tuple[LoginTokens, float]] = {}  # session id -> (tokens, expiry)
        self._lock = threading.Lock()
        self._refreshing: dict[str, threading.Lock] = {}  # session id -> one refresh at a time

    def begin(self, approve: bool = False) -> tuple[str, str]:
        """A fresh state and PKCE verifier; returns the state and where to send the browser."""
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
        now = self._clock()
        with self._lock:
            for key in [k for k, (_, exp, _) in self._pending.items() if exp <= now]:
                del self._pending[key]
            while len(self._pending) >= MAX_PENDING_LOGINS:
                del self._pending[next(iter(self._pending))]
            self._pending[state] = (verifier, now + STATE_TTL_SECONDS, approve)
        return state, self._idp.authorize_url(state, challenge_of(verifier), approve=approve)

    def complete(self, state: str, code: str) -> Session | StepUp:
        with self._lock:
            entry = self._pending.pop(state, None)  # single use
        if entry is None or entry[1] <= self._clock():
            raise LoginFailedError
        stepped_up = entry[2]
        try:
            tokens = self._idp.exchange(code, entry[0])
            principal = self._verifier.verify(tokens.access.token)
        except Exception as e:
            audit.warning("sign-in failed: code exchange or token check")
            raise LoginFailedError from e
        persona = next((p for role, p in ROLE_TO_PERSONA.items() if role in principal.roles), None)
        if persona is None or not principal.subject:
            audit.warning("sign-in refused for %s: no panel role", principal.subject or "?")
            raise LoginFailedError
        if not PERSON.fullmatch(principal.subject):  # it names the person's memory at the orchestrator
            audit.warning("sign-in refused: unsupported username")
            raise LoginFailedError
        if stepped_up and persona is not Persona.SUPERVISOR:
            audit.warning("sign-in refused for %s: approve step-up without the role", principal.subject)
            raise LoginFailedError
        if persona is Persona.SUPERVISOR and not stepped_up:
            return StepUp(*self.begin(approve=True))  # the plain hop's tokens are dropped
        session = self._sessions.start(persona, principal.subject)
        with self._lock:
            # sessions that expired or were evicted take their tokens with them (no lingering refresh tokens)
            for gone in [sid for sid in self._tokens if self._sessions.get(sid) is None]:
                del self._tokens[gone]
                self._refreshing.pop(gone, None)
            self._tokens[session.id] = (tokens, self._clock() + tokens.expires_in)
        audit.info("sign-in of %s as %s", principal.subject, persona.value)
        return session

    def credentials(self, session: Session) -> Credentials:
        """The person's access token, refreshed shortly before it expires (once, however many ask at once)."""
        tokens = self._current(session.id)
        if tokens is not None:
            return tokens.access
        with self._lock:
            refreshing = self._refreshing.setdefault(session.id, threading.Lock())
        with refreshing:
            tokens = self._current(session.id)  # another request may have refreshed while this one waited
            if tokens is not None:
                return tokens.access
            with self._lock:
                entry = self._tokens.get(session.id)
            if entry is None:
                raise LoginExpiredError
            old = entry[0]
            try:
                fresh = self._idp.refresh(old.refresh)
            except Exception as e:  # refresh token expired or revoked, or Keycloak down
                raise IdentityUnavailableError from e
            if not fresh.refresh:  # no rotation in this response: the old refresh token still holds
                fresh = LoginTokens(fresh.access, old.refresh, fresh.expires_in)
            with self._lock:
                self._tokens[session.id] = (fresh, self._clock() + fresh.expires_in)
            return fresh.access

    def _current(self, session_id: str) -> LoginTokens | None:
        """The stored tokens while they are fresh enough to use, else None; LoginExpiredError if none."""
        with self._lock:
            entry = self._tokens.get(session_id)
        if entry is None:
            raise LoginExpiredError
        tokens, expires = entry
        return tokens if expires - EARLY_REFRESH_SECONDS > self._clock() else None

    def logout(self, session_id: str) -> str:
        with self._lock:
            self._tokens.pop(session_id, None)
            self._refreshing.pop(session_id, None)
        self._sessions.end(session_id)
        return self._idp.logout_url()
