"""Inbound adapter: the AgentCore Runtime HTTP contract (POST /invocations, GET /ping, port 8080)."""

from __future__ import annotations

from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from supplychain.orchestrator.application.errors import AgentUnavailableError, InvalidPromptError
from supplychain.orchestrator.application.use_cases import AnswerQuestion


def build_app(answer: AnswerQuestion) -> BedrockAgentCoreApp:
    app = BedrockAgentCoreApp()

    @app.entrypoint
    def invoke(payload: dict[str, Any]) -> dict[str, str]:
        prompt = payload.get("prompt", "")
        try:
            return {"result": answer(prompt if isinstance(prompt, str) else "")}
        except InvalidPromptError as e:
            return {"error": str(e)}
        except AgentUnavailableError:
            return {"error": "tools or model unavailable"}

    return app
