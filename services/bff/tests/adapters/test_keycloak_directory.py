"""The Keycloak admin adapter against a scripted API (the real one: tests/integration)."""

import json

import httpx
import pytest

from supplychain.bff.adapters.keycloak_directory import KeycloakDirectory
from supplychain.bff.application.errors import (
    DirectoryUnavailableError,
    InvalidPersonError,
    NotFoundError,
    UsernameTakenError,
)
from supplychain.bff.application.ports import Person

ISSUER = "http://kc/realms/supplychain"
NEW = Person("", "bia.souza", "Bia", "Souza", "analyst", True, "")


class FakeKeycloak:
    """Just enough of the users API; ``fail`` maps "METHOD path-suffix" to a status."""

    def __init__(self) -> None:
        self.users: dict[str, dict] = {"svc": {"id": "svc", "username": "x", "serviceAccountClientId": "c"}}
        self.roles: dict[str, set[str]] = {"svc": set()}
        self.log: list[str] = []
        self.fail: dict[str, int] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:  # noqa: PLR0911 - one line per route
        path, body = request.url.path, json.loads(request.content) if "json" in str(request.headers) else None
        if path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        assert request.headers["authorization"] == "Bearer t"
        tail = path.removeprefix("/admin/realms/supplychain/users")
        key = f"{request.method} {tail}"
        self.log.append(key)
        for suffix, status in self.fail.items():
            if key.startswith(suffix.split(" ")[0]) and tail.endswith(suffix.split(" ")[1]):
                return httpx.Response(status)
        if not tail:
            if request.method == "GET":
                return httpx.Response(200, json=list(self.users.values()))
            self.users["u1"] = {"id": "u1", "createdTimestamp": 0, **body}
            self.roles["u1"] = {"default-roles-supplychain"}
            return httpx.Response(201, headers={"location": f"{request.url}/u1"})
        person, _, rest = tail.strip("/").partition("/")
        if person not in self.users:
            return httpx.Response(404)
        if rest.endswith("available"):
            return httpx.Response(200, json=[{"name": r} for r in ("analyst", "supervisor", "admin")])
        if rest.startswith("role-mappings"):
            if request.method == "GET":
                return httpx.Response(200, json=[{"name": r} for r in sorted(self.roles[person])])
            names = {r["name"] for r in body}
            change = self.roles[person].union if request.method == "POST" else self.roles[person].difference
            self.roles[person] = change(names)
            return httpx.Response(204)
        if request.method == "PUT" and not rest:
            self.users[person] = body
            return httpx.Response(204)
        return httpx.Response(200, json=self.users[person])


@pytest.fixture
def keycloak():
    return FakeKeycloak()


@pytest.fixture
def directory(keycloak):
    return KeycloakDirectory(
        httpx.Client(transport=httpx.MockTransport(keycloak)), ISSUER, "panel-admin", "secret"
    )


def test_a_new_account_is_enabled_only_after_it_has_its_role(directory, keycloak):
    person = directory.create(NEW, "temporary")
    assert (person.id, person.role, person.enabled) == ("u1", "analyst", True)
    writes = [entry for entry in keycloak.log if not entry.startswith("GET")]
    assert writes == ["POST ", "POST /u1/role-mappings/realm", "PUT /u1"]
    assert keycloak.users["u1"]["credentials"] == [
        {"type": "password", "value": "temporary", "temporary": True}
    ]


def test_a_failure_half_way_leaves_an_account_nobody_can_use(directory, keycloak):
    keycloak.fail["POST role-mappings/realm"] = 500
    with pytest.raises(DirectoryUnavailableError):
        directory.create(NEW, "temporary")
    assert keycloak.users["u1"]["enabled"] is False


def test_changing_the_role_removes_the_old_one_and_keeps_keycloaks_own(directory, keycloak):
    directory.create(NEW, "temporary")
    directory.set_role("u1", "supervisor")
    assert keycloak.roles["u1"] == {"default-roles-supplychain", "supervisor"}


def test_service_accounts_are_not_people(directory):
    assert directory.people() == []
    with pytest.raises(NotFoundError):
        directory.set_enabled("svc", False)


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (409, UsernameTakenError),
        (400, InvalidPersonError),
        (401, DirectoryUnavailableError),
        (500, DirectoryUnavailableError),
    ],
)
def test_keycloaks_refusals_become_the_panels(directory, keycloak, status, error):
    keycloak.fail["POST "] = status
    with pytest.raises(error):
        directory.create(NEW, "temporary")


def test_keycloak_down():
    def down(_request):
        raise httpx.ConnectError("10.0.0.5")

    client = httpx.Client(transport=httpx.MockTransport(down))
    with pytest.raises(DirectoryUnavailableError):
        KeycloakDirectory(client, ISSUER, "panel-admin", "s").people()
