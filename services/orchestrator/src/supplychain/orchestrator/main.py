"""Composition root: configuration → model → Strands agent → use case → AgentCore app.

Env var names follow the AWS lab (GATEWAY_URL) so the same code runs on AgentCore Runtime.
"""

from __future__ import annotations

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from supplychain.orchestrator.adapters.agentcore_app import build_app
from supplychain.orchestrator.adapters.models import ModelSettings, make_model
from supplychain.orchestrator.adapters.strands_agent import StrandsChatAgent
from supplychain.orchestrator.application.use_cases import AnswerQuestion


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore", env_file=".env")

    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-4o-mini"
    gateway_url: str = "http://127.0.0.1:8001/mcp"
    request_timeout: float = 120.0
    port: int = 8080


def create_app(settings: Settings | None = None) -> BedrockAgentCoreApp:
    s = settings or Settings()
    model = make_model(
        ModelSettings(s.llm_provider, s.ollama_base_url, s.ollama_model, s.openai_api_key, s.openai_model)
    )
    return build_app(AnswerQuestion(StrandsChatAgent(model, s.gateway_url)))
