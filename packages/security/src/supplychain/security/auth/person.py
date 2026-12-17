"""Who is behind a machine token: a short-lived, signed statement from the BFF to the orchestrator.

The agent runs with the persona's machine token and never carries a person's token (ADR 0018). Memory and
conversations still belong to one person, so the BFF says who is asking in a separate header (ADR 0026). The
statement is signed with a key only the two services hold, expires in minutes and is bound to the client of
the bearer token it travels with: it grants nothing by itself, and a token holder without the key cannot pose
as anyone.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable

import jwt

from supplychain.security.auth.errors import InvalidTokenError

# AgentCore Runtime forwards only custom headers with this prefix
PERSON_HEADER = "X-Amzn-Bedrock-AgentCore-Runtime-Custom-Person"
PERSON = re.compile(r"[A-Za-z0-9_.-]{1,64}")  # a username; never '@' or '/', which separate memory actors
AUDIENCE = "orchestrator"
LIFETIME_SECONDS = 120
MIN_KEY_BYTES = 32


class PersonAssertions:
    def __init__(self, key: str, clock: Callable[[], float] = time.time) -> None:
        if len(key.encode()) < MIN_KEY_BYTES:
            raise ValueError("PERSON_ASSERTION_KEY must have at least 32 bytes: run scripts/init-env.sh")
        self._key = key
        self._clock = clock

    def issue(self, person: str, client_id: str) -> str:
        if not PERSON.fullmatch(person):
            raise ValueError("invalid person")
        now = int(self._clock())
        claims = {"sub": person, "azp": client_id, "aud": AUDIENCE, "iat": now, "exp": now + LIFETIME_SECONDS}
        return jwt.encode(claims, self._key, algorithm="HS256")

    def verify(self, assertion: str, client_id: str) -> str:
        """The person, or InvalidTokenError: wrong key, expired, or issued for another client."""
        try:
            claims = jwt.decode(
                assertion,
                self._key,
                algorithms=["HS256"],
                audience=AUDIENCE,
                options={"require": ["exp", "sub", "azp", "aud"], "verify_exp": False, "verify_iat": False},
            )
        except jwt.PyJWTError as e:
            raise InvalidTokenError from e
        person, expires = claims["sub"], claims["exp"]
        if not isinstance(expires, int) or expires <= self._clock() or claims["azp"] != client_id:
            raise InvalidTokenError
        if not isinstance(person, str) or not PERSON.fullmatch(person):
            raise InvalidTokenError
        return person
