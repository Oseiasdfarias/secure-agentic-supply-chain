"""TaskClaims on Valkey: one hash per resource, one Lua script per operation (P16, ADR 0028).

Key ``<prefix>:<resource>`` (the orchestrator's ACL allows ``claim:*``), fields ``owner``, ``token``,
``expires_at`` (epoch ms, from the caller's clock so tests can move time) and ``done`` (JSON). The hash has no
TTL: the token must survive the lease, or a new owner could get a token an old one already used."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta

import redis

from supplychain.orchestrator.application.claims import Claim

# KEYS[1] the hash. ARGV: owner, now ms, expires ms. Returns the token, or nil while someone else holds it.
CLAIM = """
local owner = redis.call('HGET', KEYS[1], 'owner') or ''
local expires = tonumber(redis.call('HGET', KEYS[1], 'expires_at') or '0')
local token = tonumber(redis.call('HGET', KEYS[1], 'token') or '0')
if owner ~= '' and owner ~= ARGV[1] and expires > tonumber(ARGV[2]) then return false end
if owner ~= ARGV[1] then token = token + 1 end
redis.call('HSET', KEYS[1], 'owner', ARGV[1], 'token', token, 'expires_at', ARGV[3])
return token
"""

# ARGV: owner, token, now ms. Shared prefix of the fenced scripts: is this claim still the current one?
_CURRENT = """
local function current()
  return (redis.call('HGET', KEYS[1], 'owner') or '') == ARGV[1]
    and (redis.call('HGET', KEYS[1], 'token') or '') == ARGV[2]
    and tonumber(redis.call('HGET', KEYS[1], 'expires_at') or '0') > tonumber(ARGV[3])
end
"""

# ARGV: owner, token, now ms, new expires ms.
RENEW = (
    _CURRENT
    + """
if not current() then return 0 end
redis.call('HSET', KEYS[1], 'expires_at', ARGV[4])
return 1
"""
)

# ARGV: owner, token. Not fenced by time: a lapsed holder may still tidy up, a stranger may not.
RELEASE = """
local owner = redis.call('HGET', KEYS[1], 'owner') or ''
local token = redis.call('HGET', KEYS[1], 'token') or ''
if owner == ARGV[1] and token == ARGV[2] then
  redis.call('HSET', KEYS[1], 'owner', '', 'expires_at', '0')
end
return 1
"""

HOLDS = (
    _CURRENT
    + """
if current() then return 1 end
return 0
"""
)

# ARGV: owner, token, now ms, done JSON.
DONE = (
    _CURRENT
    + """
if not current() then return 0 end
redis.call('HSET', KEYS[1], 'done', ARGV[4])
return 1
"""
)


class ValkeyTaskClaims:
    def __init__(self, client: redis.Redis, clock: Callable[[], datetime], prefix: str = "claim") -> None:
        self._client = client
        self._clock = clock
        self._prefix = prefix
        self._claim = client.register_script(CLAIM)
        self._renew = client.register_script(RENEW)
        self._release = client.register_script(RELEASE)
        self._holds = client.register_script(HOLDS)
        self._done = client.register_script(DONE)

    def claim(self, resource: str, owner: str, lease: timedelta) -> Claim | None:
        now = self._clock()
        expires = now + lease
        token = self._claim(keys=[self._key(resource)], args=[owner, _ms(now), _ms(expires)])
        return None if token is None else Claim(resource, owner, int(token), _at(_ms(expires)))

    def renew(self, claim: Claim, lease: timedelta) -> Claim | None:
        now = self._clock()
        expires = now + lease
        args = [*self._fence(claim, now), _ms(expires)]
        if not self._renew(keys=[self._key(claim.resource)], args=args):
            return None
        return Claim(claim.resource, claim.owner, claim.token, _at(_ms(expires)))

    def release(self, claim: Claim) -> None:
        self._release(keys=[self._key(claim.resource)], args=[claim.owner, str(claim.token)])

    def holds(self, claim: Claim) -> bool:
        return bool(self._holds(keys=[self._key(claim.resource)], args=self._fence(claim, self._clock())))

    def done(self, claim: Claim, evidence: Mapping[str, str]) -> bool:
        now = self._clock()
        record = {**evidence, "done_at": now.isoformat(), "owner": claim.owner, "token": str(claim.token)}
        args = [*self._fence(claim, now), json.dumps(record, sort_keys=True)]
        return bool(self._done(keys=[self._key(claim.resource)], args=args))

    def last_done(self, resource: str) -> Mapping[str, str] | None:
        raw = self._client.hget(self._key(resource), "done")
        if not raw:
            return None
        done: dict[str, str] = json.loads(raw)
        return done

    def _key(self, resource: str) -> str:
        return f"{self._prefix}:{resource}"

    @staticmethod
    def _fence(claim: Claim, now: datetime) -> list[str | int]:
        return [claim.owner, str(claim.token), _ms(now)]


def _ms(t: datetime) -> int:
    return int(t.timestamp() * 1000)


def _at(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)
