"""The realm export's security properties (P04 login, approval scope), checked without starting Keycloak."""

import json
import re
from pathlib import Path

REALM = json.loads(
    (Path(__file__).resolve().parents[1] / "infra/keycloak/realm-supplychain.json").read_text()
)
CLIENTS = {c["clientId"]: c for c in REALM["clients"]}
APPROVE = "supplychain/approve"
PLACEHOLDER = re.compile(r"\$\{[A-Z_]+\}")


def test_the_approve_scope_exists_and_shows_in_the_token():
    [scope] = [s for s in REALM["clientScopes"] if s["name"] == APPROVE]
    assert scope["attributes"]["include.in.token.scope"] == "true"


def test_persona_clients_the_agent_uses_can_never_get_approve():
    for name in ("analyst-client", "supervisor-client"):
        client = CLIENTS[name]
        assert APPROVE not in client["defaultClientScopes"] + client["optionalClientScopes"]
        assert client["standardFlowEnabled"] is False


def test_panel_login_is_code_flow_with_pkce_only():
    panel = CLIENTS["panel"]
    assert panel["publicClient"] is False
    assert PLACEHOLDER.fullmatch(panel["secret"])
    assert panel["standardFlowEnabled"] is True
    assert not panel["implicitFlowEnabled"]
    assert not panel["directAccessGrantsEnabled"]
    assert not panel["serviceAccountsEnabled"]
    assert panel["attributes"]["pkce.code.challenge.method"] == "S256"
    assert all(
        re.fullmatch(r"http://(localhost|127\.0\.0\.1):80(00|88)/api/callback", u)
        for u in panel["redirectUris"]
    )
    assert panel["optionalClientScopes"] == [APPROVE]  # asked for only at the moment of deciding
    assert APPROVE not in panel["defaultClientScopes"]
    claims = {m["config"]["claim.name"] for m in panel["protocolMappers"]}
    assert {"preferred_username", "realm_access.roles"} <= claims


def test_demo_people_have_one_role_and_no_literal_password():
    roles = {r["name"] for r in REALM["roles"]["realm"]}
    assert {"analyst", "supervisor"} <= roles
    people = {u["username"]: u for u in REALM["users"] if "serviceAccountClientId" not in u}
    assert people["alice.admin"]["realmRoles"] == ["admin"]
    assert people["ana.analista"]["realmRoles"] == ["analyst"]
    assert people["sergio.supervisor"]["realmRoles"] == ["supervisor"]
    for user in people.values():
        [credential] = user["credentials"]
        assert PLACEHOLDER.fullmatch(credential["value"])  # filled from .env at import, never committed
        assert credential["temporary"] is False


def test_the_accounts_service_client_can_only_manage_users():
    """ADR 0026: if its secret leaked, the realm's clients, scopes and roles would still be out of reach."""
    client = CLIENTS["panel-admin"]
    assert PLACEHOLDER.fullmatch(client["secret"])
    assert client["serviceAccountsEnabled"] is True
    assert not any(client[f] for f in ("publicClient", "standardFlowEnabled", "directAccessGrantsEnabled"))
    assert client["fullScopeAllowed"] is False
    only_users = {"manage-users", "view-users", "query-users"}
    [account] = [u for u in REALM["users"] if u.get("serviceAccountClientId") == "panel-admin"]
    assert {k: set(v) for k, v in account["clientRoles"].items()} == {"realm-management": only_users}
    [scope] = REALM["clientScopeMappings"]["realm-management"]
    assert (scope["client"], set(scope["roles"])) == ("panel-admin", only_users)


def test_sign_in_resists_password_guessing():
    assert REALM["bruteForceProtected"] is True
    assert "length(12)" in REALM["passwordPolicy"]


def test_persona_tokens_outlive_the_longest_request():
    """A CPU-only loop may run the whole request budget (300 s): its token must not expire mid-loop."""
    from supplychain.bff.adapters.keycloak_tokens import MIN_VALIDITY_SECONDS
    from supplychain.security.budget import DEFAULT_MAX_SECONDS

    assert MIN_VALIDITY_SECONDS > DEFAULT_MAX_SECONDS
    for name in ("analyst-client", "supervisor-client"):
        lifespan = int(CLIENTS[name]["attributes"]["access.token.lifespan"])
        assert (
            lifespan >= 2 * MIN_VALIDITY_SECONDS
        )  # so a token is reused for a while, not fetched per request
