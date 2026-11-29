import pytest

from supplychain.security.auth.errors import ForbiddenError
from supplychain.security.auth.model import READ, WRITE, Credentials, Principal
from supplychain.security.auth.policy import authorize


def test_authorize_allows_and_forbids():
    analyst = Principal("analyst-client", frozenset({READ}))
    authorize(analyst, READ)
    with pytest.raises(ForbiddenError, match="forbidden: requires supplychain/write"):
        authorize(analyst, WRITE)
    assert analyst.has(READ)
    assert not analyst.has(WRITE)


def test_credentials_hide_the_token():
    creds = Credentials("eyJhbGciOiJSUzI1NiJ9.secret.sig")
    assert "secret" not in repr(creds)
    assert "secret" not in str(creds)
    assert creds.as_header() == {"Authorization": "Bearer eyJhbGciOiJSUzI1NiJ9.secret.sig"}
