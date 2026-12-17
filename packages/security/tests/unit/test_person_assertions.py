"""The BFF's signed statement of who is asking: bound to a client, short-lived, useless without the key."""

import jwt
import pytest

from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.person import LIFETIME_SECONDS, PersonAssertions

KEY = "k" * 43


def test_the_person_comes_back_for_the_same_client():
    people = PersonAssertions(KEY)
    assert people.verify(people.issue("ana.analista", "analyst-client"), "analyst-client") == "ana.analista"


def test_a_statement_for_another_client_is_refused():
    people = PersonAssertions(KEY)
    with pytest.raises(InvalidTokenError):
        people.verify(people.issue("ana.analista", "analyst-client"), "supervisor-client")


def test_it_expires():
    now = [1_000.0]
    people = PersonAssertions(KEY, clock=lambda: now[0])
    statement = people.issue("ana.analista", "analyst-client")
    now[0] += LIFETIME_SECONDS
    with pytest.raises(InvalidTokenError):
        people.verify(statement, "analyst-client")


@pytest.mark.parametrize("algorithm", ["HS256", "none"])
def test_a_forged_statement_is_refused(algorithm):
    claims = {"sub": "ana", "azp": "analyst-client", "aud": "orchestrator", "exp": 9_999_999_999}
    forged = jwt.encode(claims, "x" * 43 if algorithm == "HS256" else None, algorithm=algorithm)
    with pytest.raises(InvalidTokenError):
        PersonAssertions(KEY).verify(forged, "analyst-client")


@pytest.mark.parametrize("person", ["", "a/b", "ana@analyst-client", "x" * 65, "ana\n"])
def test_a_person_cannot_break_out_of_a_memory_actor(person):
    with pytest.raises(ValueError, match="invalid person"):
        PersonAssertions(KEY).issue(person, "analyst-client")


def test_a_short_key_is_refused():
    with pytest.raises(ValueError, match="32 bytes"):
        PersonAssertions("short")
