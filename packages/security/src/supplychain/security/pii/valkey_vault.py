"""Pseudonym vault in Valkey (Redis protocol): encrypted values, HMAC lookups, TTL, per-service ACL.

Keys (fwd/rev expire after ``ttl_seconds``, refreshed on use):
  pii:{actor}:fwd:{HMAC(kind|value)} → token        the value itself is never a key name
  pii:{actor}:rev:{token}            → AES-GCM(value) nonce‖ciphertext, aad = actor|token
  pii:{actor}:seq:{kind}             → counter for token numbers (no TTL: numbers are never reused)
  pii:vault:seq:epoch                → random id of this vault's data (a new one means the counters restarted)
Values are stored and looked up in their canonical form (``canonical.py``), so erasure finds every token.
The orchestrator's Valkey user may write ``rev`` but never read it; only the gateway resolves.
The ``eraser`` user may read ``fwd`` and delete ``fwd``/``rev``, but never read or write a value.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass

import redis
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from supplychain.security.pii.canonical import canonical
from supplychain.security.pii.errors import SecurityLayerUnavailableError
from supplychain.security.pii.model import TOKEN, PiiType

NONCE_BYTES = 12
KEY_BYTES = 32
MAX_CLAIM_ATTEMPTS = 5


@dataclass(frozen=True, slots=True, repr=False)
class ValkeyVaultSettings:
    """Connection and key material for a ValkeyVault. Never printed (holds secrets)."""

    url: str
    username: str
    password: str
    hmac_key_b64: str
    aes_key_b64: str
    ttl_seconds: int

    def __repr__(self) -> str:
        return f"ValkeyVaultSettings(url={self.url!r}, username={self.username!r}, ***)"


class ValkeyVault:
    def __init__(self, client: redis.Redis, hmac_key: bytes, aes_key: bytes, ttl_seconds: int) -> None:
        if len(hmac_key) != KEY_BYTES or len(aes_key) != KEY_BYTES:
            raise ValueError("vault keys must be 32 bytes")
        self.client = client
        self._hmac_key = hmac_key
        self._aead = AESGCM(aes_key)
        self._ttl = ttl_seconds

    @classmethod
    def connect(cls, settings: ValkeyVaultSettings) -> ValkeyVault:
        client = redis.Redis.from_url(
            settings.url,
            username=settings.username,
            password=settings.password,
            socket_timeout=3,
            socket_connect_timeout=3,
        )
        return cls(
            client,
            base64.b64decode(settings.hmac_key_b64),
            base64.b64decode(settings.aes_key_b64),
            settings.ttl_seconds,
        )

    def tokenize(self, actor: str, kind: PiiType, value: str) -> str:
        value = canonical(kind, value)
        fwd = f"pii:{actor}:fwd:{self._digest(kind, value)}"
        try:
            token = self._decode(self.client.get(fwd))
            if token is None:
                candidate = self._claim_new_token(actor, kind, value)
                if self.client.set(fwd, candidate, nx=True, ex=self._ttl):
                    return candidate
                token = self._decode(self.client.get(fwd))  # another request won the race: reuse its token
                if token is None:
                    raise SecurityLayerUnavailableError
            self.client.expire(fwd, self._ttl)  # use refreshes the TTL
            self.client.expire(f"pii:{actor}:rev:{token}", self._ttl)
            return token
        except redis.RedisError as e:
            raise SecurityLayerUnavailableError from e

    def epoch(self) -> str:
        """Identifies this vault's data. If it changes, the vault was emptied (no persistence locally) and its
        counters restarted: a token stored elsewhere before that may now name another person."""
        try:
            self.client.set("pii:vault:seq:epoch", secrets.token_hex(16), nx=True)
            epoch = self._decode(self.client.get("pii:vault:seq:epoch"))
        except redis.RedisError as e:
            raise SecurityLayerUnavailableError from e
        if epoch is None:
            raise SecurityLayerUnavailableError
        return epoch

    def _claim_new_token(self, actor: str, kind: PiiType, value: str) -> str:
        """A token number never used by this actor: the counter has no TTL, and ``rev`` is written with NX,
        so a live token can never be re-assigned to another value (even if a counter were lost)."""
        for _ in range(MAX_CLAIM_ATTEMPTS):
            candidate = f"<{kind.value}_{self.client.incr(f'pii:{actor}:seq:{kind.value}')}>"
            encrypted = self._encrypt(actor, candidate, value)
            if self.client.set(f"pii:{actor}:rev:{candidate}", encrypted, nx=True, ex=self._ttl):
                return candidate
        raise SecurityLayerUnavailableError

    def lookup(self, actor: str, kind: PiiType, value: str) -> str | None:
        try:
            return self._decode(
                self.client.get(f"pii:{actor}:fwd:{self._digest(kind, canonical(kind, value))}")
            )
        except redis.RedisError as e:
            raise SecurityLayerUnavailableError from e

    def erase(self, actor: str, kind: PiiType, value: str) -> bool:
        fwd = f"pii:{actor}:fwd:{self._digest(kind, canonical(kind, value))}"
        try:
            token = self._decode(self.client.get(fwd))
            if token is None:
                return False
            # one DEL, so no reader sees a token without its value or the reverse; the seq counter stays,
            # so this number is never handed out again (ADR 0006)
            self.client.delete(f"pii:{actor}:rev:{token}", fwd)
            return True
        except redis.RedisError as e:
            raise SecurityLayerUnavailableError from e

    def resolve(self, actor: str, token: str) -> str | None:
        if not TOKEN.fullmatch(token):
            return None
        try:
            blob = self.client.get(f"pii:{actor}:rev:{token}")
        except redis.RedisError as e:
            raise SecurityLayerUnavailableError from e
        if not isinstance(blob, bytes):
            return None
        try:
            return self._decrypt(actor, token, blob)
        except (InvalidTag, ValueError):
            return None  # tampered, moved to another key, or encrypted with another key

    def _digest(self, kind: PiiType, value: str) -> str:
        return hmac.new(self._hmac_key, f"{kind.value}|{value}".encode(), hashlib.sha256).hexdigest()

    def _encrypt(self, actor: str, token: str, value: str) -> bytes:
        nonce = os.urandom(NONCE_BYTES)
        return nonce + self._aead.encrypt(nonce, value.encode(), f"{actor}|{token}".encode())

    def _decrypt(self, actor: str, token: str, blob: bytes) -> str:
        nonce, ciphertext = blob[:NONCE_BYTES], blob[NONCE_BYTES:]
        return self._aead.decrypt(nonce, ciphertext, f"{actor}|{token}".encode()).decode()

    @staticmethod
    def _decode(raw: object) -> str | None:
        return raw.decode() if isinstance(raw, bytes) else None
