"""Valkey-only guarantees: encryption at rest, tamper detection, per-service ACL. Needs `make up`."""

import os
import secrets

import pytest

from supplychain.security.pii.errors import SecurityLayerUnavailableError
from supplychain.security.pii.model import PiiType

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1 (needs make up)"
    ),
]


@pytest.fixture
def vaults():
    from contract.test_vault_contract import unique_actor, valkey_vault

    return valkey_vault(3600, "gateway"), valkey_vault(3600, "orchestrator"), unique_actor()


def test_values_are_encrypted_at_rest(vaults):
    gateway, _, actor = vaults
    token = gateway.tokenize(actor, PiiType.CPF, "529.982.247-25")
    raw = gateway.client.get(f"pii:{actor}:rev:{token}")
    assert raw is not None
    assert b"529" not in raw
    assert b"982.247" not in raw


def test_ciphertext_is_bound_to_actor_and_token(vaults):
    gateway, _, actor = vaults
    token = gateway.tokenize(actor, PiiType.CPF, "529.982.247-25")
    stolen = gateway.client.get(f"pii:{actor}:rev:{token}")
    gateway.client.set(f"pii:{actor}-x:rev:{token}", stolen)  # copy it under another actor
    assert gateway.resolve(f"{actor}-x", token) is None  # AES-GCM aad mismatch → refused


def test_orchestrator_can_tokenize_but_never_read_real_values(vaults):
    import redis

    gateway, orchestrator, actor = vaults
    token = orchestrator.tokenize(actor, PiiType.CPF, "529.982.247-25")
    assert gateway.resolve(actor, token) == "529.982.247-25"
    with pytest.raises(redis.exceptions.NoPermissionError):
        orchestrator.client.get(f"pii:{actor}:rev:{token}")


def test_default_user_is_disabled():
    import redis

    with pytest.raises(redis.exceptions.AuthenticationError):
        redis.Redis(host="127.0.0.1", port=6379).ping()


def test_a_token_never_moves_to_another_value_when_the_counter_would_expire():
    """Regression: the per-type counter must not restart while older tokens are still alive."""
    import time

    from contract.test_vault_contract import unique_actor, valkey_vault

    vault, actor = valkey_vault(2, "gateway"), unique_actor()
    first = vault.tokenize(actor, PiiType.CPF, "529.982.247-25")
    time.sleep(1.2)
    assert vault.tokenize(actor, PiiType.CPF, "529.982.247-25") == first  # reuse refreshes the token
    time.sleep(1.2)  # the counter alone would have expired by now
    second = vault.tokenize(actor, PiiType.CPF, "111.444.777-35")
    assert second != first
    assert vault.resolve(actor, first) == "529.982.247-25"


def test_eraser_can_delete_but_never_read_or_write_values(vaults):
    import redis
    from contract.test_vault_contract import valkey_vault

    gateway, _, actor = vaults
    eraser = valkey_vault(3600, "eraser")
    token = gateway.tokenize(actor, PiiType.CPF, "529.982.247-25")
    with pytest.raises(redis.exceptions.NoPermissionError):
        eraser.client.get(f"pii:{actor}:rev:{token}")
    with pytest.raises(redis.exceptions.NoPermissionError):
        eraser.client.set(f"pii:{actor}:rev:{token}", b"x")
    with pytest.raises(SecurityLayerUnavailableError):  # NOPERM inside the vault fails closed
        eraser.tokenize(actor, PiiType.CPF, "111.444.777-35")
    assert eraser.erase(actor, PiiType.CPF, "529.982.247-25") is True
    assert gateway.resolve(actor, token) is None


def test_bff_reveal_user_cannot_delete(vaults):
    import redis
    from contract.test_vault_contract import valkey_vault

    gateway, _, actor = vaults
    token = gateway.tokenize(actor, PiiType.CPF, "529.982.247-25")
    with pytest.raises(redis.exceptions.NoPermissionError):
        valkey_vault(3600, "bff").client.delete(f"pii:{actor}:rev:{token}")


def test_the_gateway_may_delete_idempotency_keys_and_nothing_else():
    """P12: an ACL selector scopes +del to idem:*, so the gateway still cannot erase pseudonyms."""
    import redis
    from contract.test_vault_contract import env_value

    gateway = redis.Redis(
        host="127.0.0.1", port=6379, username="gateway", password=env_value("VALKEY_GATEWAY_PASSWORD")
    )
    gateway.set("idem:acl-probe", "1")
    assert gateway.delete("idem:acl-probe") == 1
    gateway.set("pii:acl-probe:fwd:x", "1", ex=60)
    with pytest.raises(redis.exceptions.NoPermissionError):
        gateway.delete("pii:acl-probe:fwd:x")


def test_the_gateways_list_and_script_grants_reach_approval_keys_only():
    """P15 review: +rpush/+lrange/+evalsha sit in an ~approval:* selector, not beside ~pii:*."""
    import redis
    from contract.test_vault_contract import env_value

    gateway = redis.Redis(
        host="127.0.0.1", port=6379, username="gateway", password=env_value("VALKEY_GATEWAY_PASSWORD")
    )
    probe = f"approval:acl-probe-{secrets.token_hex(4)}:orders"  # one per run: the gateway cannot delete it
    gateway.rpush(probe, "1")
    gateway.expire(probe, 60)
    assert gateway.lrange(probe, 0, -1) == [b"1"]
    with pytest.raises(redis.exceptions.NoPermissionError):
        gateway.rpush("pii:acl-probe:fwd:list", "1")
    with pytest.raises(redis.exceptions.NoPermissionError):
        gateway.lrange("pii:acl-probe:fwd:list", 0, -1)


def test_the_orchestrator_may_read_the_vaults_epoch(vaults):
    gateway, orchestrator, _ = vaults
    assert orchestrator.epoch() == orchestrator.epoch() == gateway.epoch()
