from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from supplychain.bff.adapters.gateway_approvals import HttpApprovals
from supplychain.bff.adapters.keycloak_login import KeycloakLogin, PanelClient
from supplychain.bff.application.errors import (
    AlreadyDecidedError,
    ApprovalForbiddenError,
    ApprovalsUnavailableError,
    NotFoundError,
)
from supplychain.security.auth.model import Credentials

ISSUER = "http://localhost:8180/realms/supplychain"
BACKCHANNEL = "http://keycloak:8080/realms/supplychain"


def login(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    panel = PanelClient("panel", "s3cret", "http://localhost:8088/api/callback")
    return KeycloakLogin(client, ISSUER, BACKCHANNEL, panel)


def test_a_supervisors_step_up_asks_for_the_approve_scope_silently():
    url = login(lambda r: httpx.Response(500)).authorize_url("st", "ch", approve=True)
    q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    assert (q["scope"], q["prompt"]) == ("openid supplychain/approve", "none")


def test_authorize_url_asks_for_code_pkce_and_openid_only():
    url = login(lambda r: httpx.Response(500)).authorize_url("st", "ch")
    parts = urlsplit(url)
    assert url.startswith(f"{ISSUER}/protocol/openid-connect/auth?")  # the browser's view of Keycloak
    q = {k: v[0] for k, v in parse_qs(parts.query).items()}
    assert q == {
        "response_type": "code",
        "client_id": "panel",
        "redirect_uri": "http://localhost:8088/api/callback",
        "scope": "openid",
        "state": "st",
        "code_challenge": "ch",
        "code_challenge_method": "S256",
    }


def test_exchange_posts_code_and_verifier_on_the_backchannel():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["form"] = parse_qs(request.content.decode())
        return httpx.Response(200, json={"access_token": "at", "refresh_token": "rt", "expires_in": 300})

    tokens = login(handler).exchange("the-code", "the-verifier")
    assert seen["url"] == f"{BACKCHANNEL}/protocol/openid-connect/token"
    assert seen["form"]["grant_type"] == ["authorization_code"]
    assert seen["form"]["code_verifier"] == ["the-verifier"]
    assert seen["form"]["client_secret"] == ["s3cret"]
    assert (tokens.access.token, tokens.refresh, tokens.expires_in) == ("at", "rt", 300)
    assert "rt" not in repr(tokens)


def test_refresh_and_errors():
    def handler(request):
        form = parse_qs(request.content.decode())
        if form["refresh_token"] == ["bad"]:
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(200, json={"access_token": "at2", "refresh_token": "rt2", "expires_in": 60})

    kc = login(handler)
    assert kc.refresh("rt").access.token == "at2"
    with pytest.raises(httpx.HTTPStatusError):
        kc.refresh("bad")


def test_logout_url_returns_to_the_panel():
    url = login(lambda r: httpx.Response(500)).logout_url()
    q = parse_qs(urlsplit(url).query)
    assert url.startswith(f"{ISSUER}/protocol/openid-connect/logout?")
    assert q["client_id"] == ["panel"]
    assert q["post_logout_redirect_uri"] == ["http://localhost:8088/"]


def approvals(status, body=None):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(status, json=body if body is not None else {})

    return HttpApprovals(httpx.Client(base_url="http://gw", transport=httpx.MockTransport(handler))), seen


def test_approvals_client_sends_the_persons_token():
    client, seen = approvals(200, {"approvals": [{"approval_id": "a1"}]})
    assert client.pending(Credentials("person")) == [{"approval_id": "a1"}]
    assert seen[0].headers["authorization"] == "Bearer person"
    assert seen[0].url.path == "/approvals"


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, ApprovalForbiddenError),
        (403, ApprovalForbiddenError),
        (404, NotFoundError),
        (409, AlreadyDecidedError),
        (500, ApprovalsUnavailableError),
    ],
)
def test_approvals_client_maps_statuses(status, error):
    client, seen = approvals(status)
    with pytest.raises(error):
        client.decide(Credentials("person"), "a1", "approve")
    assert seen[0].url.path == "/approvals/a1"


def test_changed_arguments_are_not_reported_as_already_decided():
    """The gateway refuses a record whose arguments no longer match their hash (P15): the supervisor must see
    that reason, not "already decided", which would hide a tampered record behind a harmless one."""
    from supplychain.bff.application.errors import ArgumentsChangedError

    client, _ = approvals(409, {"error": "approved arguments changed"})
    with pytest.raises(ArgumentsChangedError, match="approved arguments changed"):
        client.decide(Credentials("person"), "a1", "approve")


def test_approval_id_cannot_escape_the_route():
    client, seen = approvals(200, {})
    with pytest.raises(NotFoundError):
        client.decide(Credentials("person"), "../mcp", "approve")
    assert seen == []


def test_a_conflict_without_the_gateways_json_is_already_decided():
    """A proxy's 409 page is not JSON: the supervisor sees "already decided", not a server error."""
    page = httpx.MockTransport(lambda request: httpx.Response(409, text="<html>Conflict</html>"))
    client = HttpApprovals(httpx.Client(base_url="http://gw", transport=page))
    with pytest.raises(AlreadyDecidedError):
        client.decide(Credentials("person"), "a1", "approve")
