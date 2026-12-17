"""Directory on Keycloak's admin REST API, as the ``panel-admin`` service account.

That account holds only the user-management roles of this realm (``realm-management``: manage-users,
view-users, query-users): it cannot change clients, scopes, roles or the realm's settings."""

from __future__ import annotations

import threading
import time
from dataclasses import replace
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from supplychain.bff.application.errors import (
    DirectoryUnavailableError,
    InvalidPersonError,
    NotFoundError,
    UsernameTakenError,
)
from supplychain.bff.application.model import Persona
from supplychain.bff.application.ports import Person

PANEL_ROLES = frozenset(p.value for p in Persona)
MAX_PEOPLE = 200
EARLY_RENEWAL_SECONDS = 30


class KeycloakDirectory:
    def __init__(self, client: httpx.Client, issuer: str, client_id: str, secret: str) -> None:
        base, _, realm = issuer.rstrip("/").rpartition("/realms/")
        self._users = f"{base}/admin/realms/{realm}/users"
        self._token_url = f"{issuer.rstrip('/')}/protocol/openid-connect/token"
        self._client = client
        self._client_id = client_id
        self._secret = secret
        self._token = ("", 0.0)
        self._lock = threading.Lock()

    def people(self) -> list[Person]:
        users = self._call("GET", f"?max={MAX_PEOPLE}").json()
        return [self._person(u) for u in users if not u.get("serviceAccountClientId")]

    def get(self, person_id: str) -> Person:
        return self._person(self._representation(person_id))

    def create(self, person: Person, temporary_password: str) -> Person:
        """Created disabled and enabled last: a failure half-way leaves an account nobody can use."""
        made = self._call(
            "POST",
            "",
            {
                "username": person.username,
                "firstName": person.first_name,
                "lastName": person.last_name,
                "email": f"{person.username}@example.invalid",  # required by Keycloak; nothing is ever sent
                "emailVerified": True,
                "enabled": False,
                "credentials": [{"type": "password", "value": temporary_password, "temporary": True}],
            },
        )
        person_id = made.headers["location"].rsplit("/", 1)[-1]
        self.set_role(person_id, person.role)
        self.set_enabled(person_id, True)
        return replace(self.get(person_id), role=person.role)

    def set_role(self, person_id: str, role: str) -> None:
        path = f"/{quote(person_id, safe='')}/role-mappings/realm"
        current = [r for r in self._call("GET", path).json() if r["name"] in PANEL_ROLES]
        if role not in {r["name"] for r in current}:
            # "available" lists the roles this account may give, without the right to read the realm's setup
            offered = self._call("GET", f"{path}/available").json()
            wanted = [r for r in offered if r["name"] == role]
            if not wanted:
                raise DirectoryUnavailableError
            self._call("POST", path, wanted)
        if extra := [r for r in current if r["name"] != role]:
            self._call("DELETE", path, extra)

    def set_enabled(self, person_id: str, enabled: bool) -> None:
        self._call(
            "PUT",
            f"/{quote(person_id, safe='')}",
            self._representation(person_id) | {"enabled": enabled},
        )

    def set_temporary_password(self, person_id: str, password: str) -> None:
        self._call(
            "PUT",
            f"/{quote(person_id, safe='')}/reset-password",
            {"type": "password", "value": password, "temporary": True},
        )

    def sign_out(self, person_id: str) -> None:
        self._call("POST", f"/{quote(person_id, safe='')}/logout")

    def _representation(self, person_id: str) -> dict[str, Any]:
        user: dict[str, Any] = self._call("GET", f"/{quote(person_id, safe='')}").json()
        if user.get("serviceAccountClientId"):  # never an operator, whoever asks
            raise NotFoundError
        return user

    def _person(self, user: dict[str, Any]) -> Person:
        mapped = {r["name"] for r in self._call("GET", f"/{user['id']}/role-mappings/realm").json()}
        created = datetime.fromtimestamp(user.get("createdTimestamp", 0) / 1000, UTC)
        return Person(
            user["id"],
            user["username"],
            user.get("firstName", ""),
            user.get("lastName", ""),
            next((p.value for p in (Persona.ADMIN, Persona.SUPERVISOR, Persona.ANALYST) if p in mapped), ""),
            bool(user.get("enabled")),
            created.isoformat(),
        )

    def _call(self, method: str, path: str, body: Any = None) -> httpx.Response:
        try:
            response = self._client.request(
                method,
                f"{self._users}{path}",
                json=body,
                headers={"Authorization": f"Bearer {self._access_token()}"},
            )
        except httpx.HTTPError as e:
            raise DirectoryUnavailableError from e
        if response.status_code == HTTPStatus.NOT_FOUND:
            raise NotFoundError
        if response.status_code == HTTPStatus.CONFLICT:
            raise UsernameTakenError
        if response.status_code == HTTPStatus.BAD_REQUEST:
            raise InvalidPersonError("the identity provider refused these details")
        if response.is_error:
            raise DirectoryUnavailableError
        return response

    def _access_token(self) -> str:
        with self._lock:
            token, expires = self._token
            if expires > time.monotonic():
                return token
            response = self._client.post(
                self._token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._client_id,
                    "client_secret": self._secret,
                },
            )
            response.raise_for_status()
            body = response.json()
            lifetime = max(0, int(body.get("expires_in", 60)) - EARLY_RENEWAL_SECONDS)
            self._token = (str(body["access_token"]), time.monotonic() + lifetime)
            return self._token[0]
