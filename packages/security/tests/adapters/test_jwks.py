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
from supplychain.security.auth.jwks import JwksTokenVerifier
from supplychain.security.auth.model import READ, WRITE

ISSUER = "http://localhost:8180/realms/supplychain"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
KID = "test-key"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def jwks_url():
    jwk = json.loads(RSAAlgorithm.to_jwk(KEY.public_key()))
    body = json.dumps({"keys": [jwk | {"kid": KID, "use": "sig", "alg": "RS256"}]}).encode()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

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
        "scope": "profile supplychain/read",
        "iat": now,
        "exp": now + 300,
    } | claims
    return jwt.encode(payload, key, algorithm="RS256", headers={"kid": KID})


def verifier(url: str, timeout: float = 5.0) -> JwksTokenVerifier:
    return JwksTokenVerifier(ISSUER, url, frozenset({"analyst-client", "supervisor-client"}), timeout=timeout)


def test_valid_token_gives_principal(jwks_url):
    p = verifier(jwks_url).verify(token(azp="supervisor-client", scope="supplychain/read supplychain/write"))
    assert p.client_id == "supervisor-client"
    assert p.scopes >= {READ, WRITE}


def test_cognito_style_client_id_claim(jwks_url):
    t = token(azp=None, client_id="analyst-client")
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
