"""Inbound adapter: the AgentCore Runtime HTTP contract (POST /invocations, GET /ping, port 8080)."""

from __future__ import annotations

import logging
from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from supplychain.orchestrator.application.errors import AgentUnavailableError, InvalidPromptError
from supplychain.orchestrator.application.use_cases import AnswerQuestion

logger = logging.getLogger(__name__)

BAD_REQUEST = {"error": "expected a JSON object with a prompt"}
UNAVAILABLE = {"error": "tools or model unavailable"}


def build_app(answer: AnswerQuestion) -> BedrockAgentCoreApp:
    app = BedrockAgentCoreApp()

    @app.entrypoint
    def invoke(payload: Any) -> dict[str, str]:  # any JSON value may arrive; only objects are valid
        if not isinstance(payload, dict):
            return BAD_REQUEST
        prompt = payload.get("prompt", "")
        try:
            return {"result": answer(prompt if isinstance(prompt, str) else "")}
        except InvalidPromptError as e:
            return {"error": str(e)}
        except AgentUnavailableError as e:
            # Log the cause for operators; never the prompt (it may hold personal data).
            cause = e.__cause__
            logger.error("agent unavailable: %s", type(cause).__name__, exc_info=cause)
            return UNAVAILABLE

    return app
