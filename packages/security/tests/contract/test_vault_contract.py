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


def eraser_for(vault, ttl: int = 3600):
    """The vault itself in memory; on Valkey, erasure goes through its own ACL user (delete, never read)."""
    from supplychain.security.pii.vaults import InMemoryVault

    return vault if isinstance(vault, InMemoryVault) else valkey_vault(ttl, "eraser")


@pytest.mark.parametrize(
    "form",
    [
        "52998224725",
        "529 982 247 25",
        "\uff15\uff12\uff19.\uff19\uff18\uff12.\uff12\uff14\uff17-\uff12\uff15",
        " 529.982.247-25 ",
    ],
)
def test_cpf_surface_forms_share_one_token(make_vault, form):
    vault, actor = make_vault(3600), unique_actor()
    token = vault.tokenize(actor, PiiType.CPF, "529.982.247-25")
    assert vault.tokenize(actor, PiiType.CPF, form) == token
    assert vault.resolve(actor, token) == "529.982.247-25"  # stored in the canonical form


def test_erase_unlinks_the_token_and_its_number_is_never_reused(make_vault):
    vault, actor = make_vault(3600), unique_actor()
    token = vault.tokenize(actor, PiiType.CPF, "529.982.247-25")
    other = vault.tokenize(actor, PiiType.CPF, "111.444.777-35")
    assert eraser_for(vault).erase(actor, PiiType.CPF, "52998224725") is True  # any surface form
    assert vault.resolve(actor, token) is None
    assert vault.resolve(actor, other) == "111.444.777-35"  # nobody else is touched
    again = vault.tokenize(actor, PiiType.CPF, "529.982.247-25")  # seen again later: a new token
    assert again not in (token, other)
    assert vault.resolve(actor, token) is None  # the erased token never points anywhere again


def test_erasing_an_unknown_value_is_false(make_vault):
    vault, actor = make_vault(3600), unique_actor()
    assert eraser_for(vault).erase(actor, PiiType.CPF, "529.982.247-25") is False


def test_lookup_finds_the_token_without_creating_one_and_never_after_erasure(make_vault):
    vault, actor = make_vault(3600), unique_actor()
    assert eraser_for(vault).lookup(actor, PiiType.CPF, "529.982.247-25") is None  # unknown: nothing created
    assert eraser_for(vault).lookup(actor, PiiType.CPF, "529.982.247-25") is None
    token = vault.tokenize(actor, PiiType.CPF, "529.982.247-25")
    assert token == "<CPF_1>"  # lookup did not use up a number
    assert eraser_for(vault).lookup(actor, PiiType.CPF, "52998224725") == token  # any surface form
    eraser_for(vault).erase(actor, PiiType.CPF, "529.982.247-25")
    assert eraser_for(vault).lookup(actor, PiiType.CPF, "529.982.247-25") is None


def test_the_epoch_is_stable_while_the_vault_keeps_its_data(make_vault):
    vault = make_vault(3600)
    assert vault.epoch() == vault.epoch()
    vault.tokenize(unique_actor(), PiiType.CPF, "529.982.247-25")
    assert vault.epoch() == vault.epoch()
