"""Real Keycloak tokens verified by our JwksTokenVerifier. Needs `make up` (marker: integration)."""

import os
import subprocess
from pathlib import Path

import pytest

from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.jwks import JwksTokenVerifier
from supplychain.security.auth.model import READ, WRITE

ROOT = Path(__file__).resolve().parents[2]
ISSUER = "http://localhost:8180/realms/supplychain"
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1 (needs make up)"
    ),
]


def token(persona: str) -> str:
    out = subprocess.run(
        [str(ROOT / "scripts/token.sh"), persona], check=True, capture_output=True, text=True
    )
    return out.stdout.strip()


@pytest.fixture(scope="module")
def verifier() -> JwksTokenVerifier:
    jwks = f"{ISSUER}/protocol/openid-connect/certs"
    return JwksTokenVerifier(ISSUER, jwks, frozenset({"analyst-client", "supervisor-client"}))


def test_analyst_token_is_read_only(verifier):
    p = verifier.verify(token("analyst"))
    assert p.client_id == "analyst-client"
    assert p.has(READ)
    assert not p.has(WRITE)


def test_supervisor_token_can_write(verifier):
    p = verifier.verify(token("supervisor"))
    assert p.client_id == "supervisor-client"
    assert p.has(WRITE)


def test_tampered_token_is_rejected(verifier):
    t = token("analyst")
    head, body, sig = t.split(".")
    with pytest.raises(InvalidTokenError):
        verifier.verify(f"{head}.{body}.{sig[::-1]}")
