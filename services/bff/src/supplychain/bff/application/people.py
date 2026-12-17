"""The administrator's one duty: who may use the panel, and as what.

The identity provider keeps the accounts and the passwords; nothing about them is stored here. A password set
from the panel is temporary: it is shown to the administrator once and replaced by the person at sign-in. Any
change that takes access away also ends the person's open sessions. There is no delete: a new account reusing
the name would inherit the old one's conversations.
"""

from __future__ import annotations

import logging
import re
import secrets

from supplychain.bff.application.errors import AdminsOnlyError, InvalidPersonError, OwnAccountError
from supplychain.bff.application.model import Persona, Session
from supplychain.bff.application.ports import Directory, Person
from supplychain.bff.application.sessions import Sessions

audit = logging.getLogger("supplychain.audit")
USERNAME = re.compile(r"[a-z][a-z0-9._-]{2,31}")
NAME = re.compile(r"[^\W\d_](?:[^\W\d_]|[ .'-]){0,59}")  # letters of any language, spaces, . ' -
TEMPORARY_PASSWORD_BYTES = 15  # 20 URL-safe characters


class ManagePeople:
    def __init__(self, directory: Directory, sessions: Sessions) -> None:
        self._directory = directory
        self._sessions = sessions

    def everyone(self, session: Session) -> list[Person]:
        _require_admin(session)
        return sorted(self._directory.people(), key=lambda p: p.username)

    def create(
        self, session: Session, username: str, first_name: str, last_name: str, role: Persona
    ) -> tuple[Person, str]:
        """The new account and its temporary password, which cannot be read again."""
        _require_admin(session)
        username, first, last = username.strip().lower(), first_name.strip(), last_name.strip()
        if not USERNAME.fullmatch(username):
            raise InvalidPersonError("username: 3 to 32 of a-z, 0-9, '.', '_' or '-', starting with a letter")
        if not NAME.fullmatch(first) or not NAME.fullmatch(last):
            raise InvalidPersonError("first and last name: letters only, up to 60")
        password = _temporary_password()
        person = self._directory.create(Person("", username, first, last, role.value, True, ""), password)
        audit.info("operator %s created as %s by %s", username, role.value, session.username)
        return person, password

    def change(
        self, session: Session, person_id: str, role: Persona | None = None, enabled: bool | None = None
    ) -> Person:
        person = self._someone_else(session, person_id)
        if role is not None and role.value != person.role:
            self._directory.set_role(person_id, role.value)
            audit.info("operator %s is now %s, by %s", person.username, role.value, session.username)
        if enabled is not None and enabled != person.enabled:
            self._directory.set_enabled(person_id, enabled)
            state = "enabled" if enabled else "disabled"
            audit.info("operator %s %s by %s", person.username, state, session.username)
        self._end_sessions(person)
        return self._directory.get(person_id)

    def reset_password(self, session: Session, person_id: str) -> str:
        person = self._someone_else(session, person_id)
        password = _temporary_password()
        self._directory.set_temporary_password(person_id, password)
        audit.info("password of operator %s reset by %s", person.username, session.username)
        self._end_sessions(person)
        return password

    def _someone_else(self, session: Session, person_id: str) -> Person:
        """Administrators never change themselves, so the last one can never lock everybody out."""
        _require_admin(session)
        person = self._directory.get(person_id)
        if person.username == session.username:
            raise OwnAccountError
        return person

    def _end_sessions(self, person: Person) -> None:
        self._sessions.end_person(person.username)  # first: it cannot fail
        self._directory.sign_out(person.id)


def _require_admin(session: Session) -> None:
    if session.persona is not Persona.ADMIN or not session.username:
        audit.warning("people administration refused for %s", session.username or session.persona.value)
        raise AdminsOnlyError


def _temporary_password() -> str:
    return secrets.token_urlsafe(TEMPORARY_PASSWORD_BYTES)
