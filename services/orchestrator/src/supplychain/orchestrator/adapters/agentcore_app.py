"""Inbound adapter: the AgentCore Runtime HTTP contract (POST /invocations, GET /ping, port 8080).

AgentCore Runtime validates the inbound JWT itself (lab challenge B); locally the same check runs in
``BearerAuthMiddleware`` so the handler always receives an authenticated, authorized caller.
"""

from __future__ import annotations

import logging
from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from bedrock_agentcore.runtime.context import RequestContext

from supplychain.orchestrator.adapters.auth_middleware import BearerAuthMiddleware
from supplychain.orchestrator.application.errors import AgentUnavailableError, InvalidPromptError
from supplychain.orchestrator.application.use_cases import AnswerQuestion
from supplychain.security.auth.errors import ForbiddenError
from supplychain.security.auth.ports import TokenVerifier

logger = logging.getLogger(__name__)

BAD_REQUEST = {"error": "expected a JSON object with a prompt"}
UNAVAILABLE = {"error": "tools or model unavailable"}
FORBIDDEN = {"error": "forbidden"}


def build_app(answer: AnswerQuestion, verifier: TokenVerifier) -> BedrockAgentCoreApp:
    app = BedrockAgentCoreApp()
    app.add_middleware(BearerAuthMiddleware, verifier=verifier)

    @app.entrypoint
    def invoke(payload: Any, context: RequestContext) -> dict[str, str]:  # any JSON value may arrive
        if not isinstance(payload, dict):
            return BAD_REQUEST
        state = context.request.state if context.request is not None else None
        caller, credentials = getattr(state, "principal", None), getattr(state, "credentials", None)
        if caller is None or credentials is None:  # the middleware guarantees both; refuse if bypassed
            return FORBIDDEN
        prompt = payload.get("prompt", "")
        try:
            return {"result": answer(prompt if isinstance(prompt, str) else "", caller, credentials)}
        except InvalidPromptError as e:
            return {"error": str(e)}
        except ForbiddenError:
            return FORBIDDEN
        except AgentUnavailableError as e:
            # Log the cause for operators; never the prompt or the token.
            cause = e.__cause__
            logger.error("agent unavailable: %s", type(cause).__name__, exc_info=cause)
            return UNAVAILABLE

    return app
