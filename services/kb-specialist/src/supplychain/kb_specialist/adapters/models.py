"""Model factory (Strategy), the same as the orchestrator's: services stay independently deployable."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import SecretStr
from strands.models import Model
from strands.models.ollama import OllamaModel
from strands.models.openai import OpenAIModel


@dataclass(frozen=True, slots=True)
class ModelSettings:
    provider: str
    ollama_base_url: str
    ollama_model: str
    openai_api_key: SecretStr  # repr shows '**********'
    openai_model: str
    request_timeout: float = 120.0  # seconds; a stuck model must not hold a request forever


def make_model(s: ModelSettings) -> Model:
    """``ollama`` (local, default), ``openai`` (demos) or ``bedrock`` (AWS phase)."""
    if s.provider == "ollama":
        return OllamaModel(
            s.ollama_base_url, model_id=s.ollama_model, ollama_client_args={"timeout": s.request_timeout}
        )
    if s.provider == "openai":
        key = s.openai_api_key.get_secret_value()
        if not key:
            raise ValueError("OPENAI_API_KEY is required when LLM_PROVIDER=openai")
        return OpenAIModel(
            client_args={"api_key": key, "timeout": s.request_timeout}, model_id=s.openai_model
        )
    if s.provider == "bedrock":
        raise NotImplementedError("the bedrock provider arrives with the AWS phase")
    raise ValueError("unknown LLM_PROVIDER; use ollama, openai or bedrock")
