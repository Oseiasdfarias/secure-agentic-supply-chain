"""The same contract for every PseudonymVault: in-memory always, Valkey with RUN_INTEGRATION=1 (make up)."""

import os
import time
from pathlib import Path

import pytest

from supplychain.security.pii.model import PiiType
from supplychain.security.pii.vaults import InMemoryVault

ROOT = Path(__file__).resolve().parents[4]
INTEGRATION = os.environ.get("RUN_INTEGRATION") == "1"


def env_value(key: str) -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1]
    raise KeyError(key)


def valkey_vault(ttl: int, user: str = "gateway"):
    from supplychain.security.pii.valkey_vault import ValkeyVault, ValkeyVaultSettings

    return ValkeyVault.connect(
        ValkeyVaultSettings(
            url="redis://127.0.0.1:6379/0",
            username=user,
            password=env_value(f"VALKEY_{user.upper()}_PASSWORD"),
            hmac_key_b64=env_value("VAULT_HMAC_KEY"),
            aes_key_b64=env_value("VAULT_AES_KEY"),
            ttl_seconds=ttl,
        )
    )


FACTORIES = [pytest.param(lambda ttl: InMemoryVault(ttl_seconds=ttl), id="in-memory")]
if INTEGRATION:
    FACTORIES.append(pytest.param(valkey_vault, id="valkey", marks=pytest.mark.integration))


def unique_actor() -> str:
    return f"test-{time.monotonic_ns()}"


@pytest.fixture(params=FACTORIES)
def make_vault(request):
    return request.param


def test_round_trip(make_vault):
    vault, actor = make_vault(3600), unique_actor()
    token = vault.tokenize(actor, PiiType.CPF, "529.982.247-25")
    assert token == "<CPF_1>"
    assert vault.resolve(actor, token) == "529.982.247-25"


def test_tokens_are_stable_per_actor_and_isolated_between_actors(make_vault):
    vault, a, b = make_vault(3600), unique_actor(), unique_actor() + "-b"
    assert vault.tokenize(a, PiiType.PERSON, "Ana Souza") == vault.tokenize(a, PiiType.PERSON, "Ana Souza")
    token_b = vault.tokenize(b, PiiType.PERSON, "Ana Souza")
    assert vault.resolve(b, token_b) == "Ana Souza"
    assert vault.resolve(a + "-other", "<PERSON_1>") is None


def test_numbering_per_type(make_vault):
    vault, actor = make_vault(3600), unique_actor()
    assert vault.tokenize(actor, PiiType.CPF, "529.982.247-25") == "<CPF_1>"
    assert vault.tokenize(actor, PiiType.CPF, "111.444.777-35") == "<CPF_2>"
    assert vault.tokenize(actor, PiiType.PERSON, "Ana Souza") == "<PERSON_1>"


def test_garbage_and_unknown_tokens_resolve_to_none(make_vault):
    vault, actor = make_vault(3600), unique_actor()
    for token in ("<CPF_99>", "nonsense", "", "<CPF_1"):
        assert vault.resolve(actor, token) is None


def test_ttl_expiry(make_vault):
    vault, actor = make_vault(1), unique_actor()
    token = vault.tokenize(actor, PiiType.EMAIL, "a@example.com")
    time.sleep(1.3)
    assert vault.resolve(actor, token) is None
