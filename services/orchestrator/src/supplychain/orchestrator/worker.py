"""usage: python -m supplychain.orchestrator.worker  (async mode, P12; same env as the orchestrator)

Consumes questions from a Valkey Stream (consumer group ``workers``) and keeps each result for an hour under
``result:<job id>``. Each session has one owner at a time (``claim:session:<id>``, P16): several workers can
run side by side without two of them answering one conversation at once. A job carries the prompt, the
caller's access token and the agent session id. The token is verified when the job runs, so a job that
waited past the token's expiry is refused, not run with stale rights. The job id is the question's
idempotency key: a redelivered job never repeats a write.
"""

from __future__ import annotations

import logging
import os
import secrets
import socket
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

import redis

from supplychain.orchestrator.adapters.valkey_claims import ValkeyTaskClaims
from supplychain.orchestrator.adapters.valkey_queue import ValkeyJobQueue, ValkeyResults
from supplychain.orchestrator.application.errors import InvalidPromptError
from supplychain.orchestrator.application.jobs import Handler, Job, Worker
from supplychain.orchestrator.application.memory import InvalidSessionError
from supplychain.orchestrator.application.use_cases import Answer
from supplychain.orchestrator.main import Settings, build_answer
from supplychain.security.auth.errors import ForbiddenError, InvalidTokenError
from supplychain.security.auth.model import Credentials, Principal
from supplychain.security.auth.ports import TokenVerifier
from supplychain.security.pii.errors import PiiBlockedError

log = logging.getLogger(__name__)
BLOCK_MS = 5000
AnswerFn = Callable[..., Answer]


def make_handler(answer: AnswerFn, verifier: TokenVerifier) -> Handler:
    def handle(job: Job) -> Mapping[str, Any]:
        token = job.payload.get("token", "")
        try:
            caller: Principal = verifier.verify(token)
        except InvalidTokenError:
            return {"error": "sign in again"}  # retrying cannot fix an expired token
        try:
            reply = answer(
                job.payload.get("prompt", ""),
                caller,
                Credentials(token),
                job.payload.get("session") or None,
                request_key=job.id,
            )
        except (InvalidPromptError, PiiBlockedError, InvalidSessionError) as e:
            return {"error": str(e)}  # a refusal is an answer; retrying cannot change it
        except ForbiddenError:
            return {"error": "forbidden"}
        # AgentUnavailableError / SecurityLayerUnavailableError propagate: the job stays unacked, retried
        return {"result": reply.text, "trace": [event.to_dict() for event in reply.trace]}

    return handle


def main() -> None:  # pragma: no cover - wiring, exercised by `make run-worker`
    s = Settings()
    answer, verifier = build_answer(s)
    password = s.valkey_orchestrator_password.get_secret_value()
    # redis-py reads with a 5 s socket timeout by default: it must outlast the blocking read
    client = redis.Redis.from_url(
        s.valkey_url, username=s.valkey_username, password=password, socket_timeout=BLOCK_MS / 1000 + 10
    )
    consumer = f"{socket.gethostname()}-{os.getpid()}"
    claims = ValkeyTaskClaims(client, lambda: datetime.now(UTC))  # P16: one worker per session at a time
    worker = Worker(
        ValkeyJobQueue(client),
        ValkeyResults(client),
        make_handler(answer, verifier),
        claims=claims,
        # a restarted container keeps its hostname and often pid 1: the random part makes it a new owner
        owner=f"{socket.gethostname()}:{os.getpid()}:{secrets.token_hex(4)}",
    )
    log.info("worker %s consuming queue:questions", consumer)
    while True:
        worker.run_once(consumer, block_ms=BLOCK_MS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
