import http.server
import json
import socket
import threading
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.jwks import JwksOptions, JwksTokenVerifier
from supplychain.security.auth.model import READ, WRITE

ISSUER = "http://localhost:8180/realms/supplychain"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
KID = "test-key"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def jwks_body(*keys: tuple[str, object]) -> bytes:
    entries = [
        json.loads(RSAAlgorithm.to_jwk(k.public_key())) | {"kid": kid, "use": "sig", "alg": "RS256"}
        for kid, k in keys
    ]
    return json.dumps({"keys": entries}).encode()


SERVED = {"body": jwks_body((KID, KEY))}  # what the fake JWKS endpoint returns (tests may rotate it)


@pytest.fixture(scope="module")
def jwks_url():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(SERVED["body"])

        def log_message(self, *args):
            pass

    port = free_port()
    server = http.server.HTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{port}/certs"
    server.shutdown()


def token(key=KEY, **claims) -> str:
    now = int(time.time())
    payload = {
        "iss": ISSUER,
        "azp": "analyst-client",
        "typ": "Bearer",
        "scope": "profile supplychain/read",
        "iat": now,
        "exp": now + 300,
    } | claims
    return jwt.encode(payload, key, algorithm="RS256", headers={"kid": KID})


def verifier(url: str, timeout: float = 5.0) -> JwksTokenVerifier:
    return JwksTokenVerifier(
        ISSUER, url, frozenset({"analyst-client", "supervisor-client"}), JwksOptions(timeout=timeout)
    )


def test_valid_token_gives_principal(jwks_url):
    p = verifier(jwks_url).verify(token(azp="supervisor-client", scope="supplychain/read supplychain/write"))
    assert p.client_id == "supervisor-client"
    assert p.scopes >= {READ, WRITE}


def test_a_user_token_carries_the_person_and_their_roles(jwks_url):
    """Authorization-code tokens (P04 login): the person and realm roles come from Keycloak's claims."""
    t = token(
        azp="analyst-client",
        scope="openid supplychain/approve",
        preferred_username="sergio.supervisor",
        realm_access={"roles": ["supervisor", "offline_access", 7]},
    )
    p = verifier(jwks_url).verify(t)
    assert p.subject == "sergio.supervisor"
    assert p.roles == frozenset({"supervisor", "offline_access"})


def test_a_client_token_has_no_person(jwks_url):
    p = verifier(jwks_url).verify(token())
    assert (p.subject, p.roles) == ("", frozenset())


def test_cognito_style_client_id_claim(jwks_url):
    t = token(azp=None, typ=None, client_id="analyst-client", token_use="access")
    assert verifier(jwks_url).verify(t).client_id == "analyst-client"


def unsigned() -> str:
    return jwt.encode({"iss": ISSUER, "azp": "analyst-client", "scope": READ}, None, algorithm="none")


def hs256() -> str:
    """Algorithm-confusion attempt: an HMAC-signed token must never be accepted."""
    return jwt.encode({"iss": ISSUER, "azp": "analyst-client", "scope": READ}, "k" * 32, algorithm="HS256")


@pytest.mark.parametrize(
    "bad",
    [
        lambda: token(exp=int(time.time()) - 120),
        lambda: token(nbf=int(time.time()) + 600),
        lambda: token(iss="http://evil/realms/supplychain"),
        lambda: token(key=OTHER_KEY),
        lambda: token(azp="unknown-client"),
        unsigned,
        hs256,
        lambda: "not-a-jwt",
        lambda: "",
    ],
    ids=[
        "expired",
        "nbf-future",
        "wrong-iss",
        "other-key",
        "client-not-allowed",
        "alg-none",
        "hs256",
        "malformed",
        "empty",
    ],
)
def test_rejects_bad_tokens(jwks_url, bad):
    with pytest.raises(InvalidTokenError):
        verifier(jwks_url).verify(bad())


def test_jwks_unreachable_fails_closed():
    started = time.monotonic()
    with pytest.raises(InvalidTokenError):
        verifier(f"http://127.0.0.1:{free_port()}/certs", timeout=2).verify(token())
    assert time.monotonic() - started < 5


def test_errors_do_not_contain_token(jwks_url):
    t = token(exp=int(time.time()) - 120)
    with pytest.raises(InvalidTokenError) as exc:
        verifier(jwks_url).verify(t)
    assert t not in str(exc.value)
    assert t.split(".")[1] not in str(exc.value)


def test_id_token_is_not_an_access_token(jwks_url):
    with pytest.raises(InvalidTokenError):
        verifier(jwks_url).verify(token(typ="ID"))
    with pytest.raises(InvalidTokenError):
        verifier(jwks_url).verify(token(typ=None))


def test_header_without_kid_or_with_other_alg_is_rejected_before_any_fetch():
    hang = socket.socket()
    hang.bind(("127.0.0.1", 0))
    hang.listen()  # a fetch would wait for the timeout: only a pre-check can be fast
    url = f"http://127.0.0.1:{hang.getsockname()[1]}/certs"
    no_kid = jwt.encode({"iss": ISSUER}, KEY, algorithm="RS256")
    other_alg = jwt.encode({"iss": ISSUER}, KEY, algorithm="RS512", headers={"kid": KID})
    for t in (no_kid, other_alg):
        started = time.monotonic()
        with pytest.raises(InvalidTokenError):
            verifier(url).verify(t)
        assert time.monotonic() - started < 0.2
    hang.close()


def test_jwks_that_never_answers_times_out():
    hang = socket.socket()
    hang.bind(("127.0.0.1", 0))
    hang.listen()  # accepts connections, never replies
    url = f"http://127.0.0.1:{hang.getsockname()[1]}/certs"
    started = time.monotonic()
    with pytest.raises(InvalidTokenError):
        verifier(url, timeout=1).verify(token())
    assert time.monotonic() - started < 4
    hang.close()


def test_removed_key_stops_being_trusted_after_the_jwks_cache_expires(jwks_url):
    rotated = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    v = JwksTokenVerifier(ISSUER, jwks_url, frozenset({"analyst-client"}), JwksOptions(jwks_cache_seconds=1))
    old = token()
    assert v.verify(old).client_id == "analyst-client"
    SERVED["body"] = jwks_body(("rotated", rotated))  # the admin removes the old key
    try:
        time.sleep(1.2)
        with pytest.raises(InvalidTokenError):
            v.verify(old)
    finally:
        SERVED["body"] = jwks_body((KID, KEY))
