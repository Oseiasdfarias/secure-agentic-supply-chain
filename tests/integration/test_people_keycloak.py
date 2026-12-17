"""ADR 0026 against the real Keycloak: the panel-admin service account manages operators and nothing more.
Needs Keycloak (`make up`)."""

import os
import secrets

import httpx
import pytest
from integration.test_login_keycloak import (
    ISSUER,
    Browser,
    browser_sign_in,
    code_of,
    env_value,
    login,
)

from supplychain.bff.adapters.keycloak_directory import KeycloakDirectory
from supplychain.bff.application.errors import NotFoundError, UsernameTakenError
from supplychain.bff.application.login import LoginFailedError
from supplychain.bff.application.model import Persona
from supplychain.bff.application.ports import Person

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1 (needs Keycloak)"
    ),
]
NEW_PASSWORD = "a-long-new-password-" + secrets.token_hex(4)


@pytest.fixture
def directory():
    return KeycloakDirectory(
        httpx.Client(timeout=10), ISSUER, "panel-admin", env_value("PANEL_ADMIN_CLIENT_SECRET")
    )


@pytest.fixture
def bia(directory):
    username = f"it.{secrets.token_hex(4)}"
    person = directory.create(
        Person("", username, "Bia", "D'Ávila", "analyst", True, ""), "temporary-password-1"
    )
    yield person
    directory._call("DELETE", f"/{person.id}")  # the panel never deletes; a test leaves nothing behind


def first_sign_in(username: str, temporary: str, new: str):
    """Signs in with the temporary password and answers Keycloak's "update password" page."""
    flow, browser = login(), Browser()
    state, url = flow.begin()
    page = browser.post_form(url, username, temporary)
    assert page.status_code == 302, "a temporary password must not complete the sign-in"
    done = browser.update_password(page.headers["location"], new)
    return flow.complete(state, code_of(done, state))


def test_a_new_operator_changes_the_temporary_password_and_signs_in(directory, bia):
    assert (bia.role, bia.enabled) == ("analyst", True)
    session = first_sign_in(bia.username, "temporary-password-1", NEW_PASSWORD)
    assert (session.persona, session.username) == (Persona.ANALYST, bia.username)
    assert browser_sign_in(login(), bia.username, NEW_PASSWORD).username == bia.username


def test_the_role_is_replaced_never_added(directory, bia):
    directory.set_role(bia.id, "supervisor")
    assert directory.get(bia.id).role == "supervisor"
    directory.set_role(bia.id, "analyst")
    assert directory.get(bia.id).role == "analyst"
    first_sign_in(bia.username, "temporary-password-1", NEW_PASSWORD)
    assert browser_sign_in(login(), bia.username, NEW_PASSWORD).persona is Persona.ANALYST


def test_a_disabled_operator_cannot_sign_in_and_keeps_their_details(directory, bia):
    directory.set_enabled(bia.id, False)
    after = directory.get(bia.id)
    assert (after.enabled, after.first_name, after.last_name) == (False, "Bia", "D'Ávila")
    page = Browser().post_form(login().begin()[1], bia.username, "temporary-password-1")
    assert page.status_code == 200  # the form again, no code


def test_a_password_reset_invalidates_the_old_one(directory, bia):
    first_sign_in(bia.username, "temporary-password-1", NEW_PASSWORD)
    directory.set_temporary_password(bia.id, "temporary-password-2")
    directory.sign_out(bia.id)
    assert Browser().post_form(login().begin()[1], bia.username, NEW_PASSWORD).status_code == 200
    first_sign_in(bia.username, "temporary-password-2", NEW_PASSWORD + "x")


def test_a_username_is_unique_and_service_accounts_are_invisible(directory, bia):
    with pytest.raises(UsernameTakenError):
        directory.create(bia, "temporary-password-1")
    names = {p.username for p in directory.people()}
    assert bia.username in names
    assert {"alice.admin", "ana.analista", "sergio.supervisor"} <= names
    assert not any(n.startswith("service-account") for n in names)
    with pytest.raises(NotFoundError):
        directory.get("00000000-0000-4000-8000-000000000000")


def test_the_demo_administrator_signs_in_as_admin():
    session = browser_sign_in(login(), "alice.admin", env_value("DEMO_ADMIN_PASSWORD"))
    assert session.persona is Persona.ADMIN


def test_the_service_account_cannot_touch_the_realms_setup(directory):
    admin = ISSUER.replace("/realms/", "/admin/realms/")
    headers = {"Authorization": f"Bearer {directory._access_token()}"}
    for method, path in (("GET", "/clients"), ("PUT", ""), ("POST", "/roles"), ("GET", "/events")):
        assert httpx.request(method, f"{admin}{path}", headers=headers, json={}).status_code == 403, path


def test_an_account_without_a_panel_role_cannot_sign_in(directory, bia):
    current = directory._call("GET", f"/{bia.id}/role-mappings/realm").json()
    directory._call(
        "DELETE", f"/{bia.id}/role-mappings/realm", [r for r in current if r["name"] == "analyst"]
    )
    assert directory.get(bia.id).role == ""
    with pytest.raises(LoginFailedError):
        first_sign_in(bia.username, "temporary-password-1", NEW_PASSWORD)
