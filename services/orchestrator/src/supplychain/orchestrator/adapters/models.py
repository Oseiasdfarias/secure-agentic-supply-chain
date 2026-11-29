"""Model factory (Strategy): the LLM is chosen by configuration, never hard-coded."""

from __future__ import annotations

from dataclasses import dataclass

from strands.models import Model
from strands.models.ollama import OllamaModel
from strands.models.openai import OpenAIModel


@dataclass(frozen=True, slots=True)
class ModelSettings:
    provider: str
    ollama_base_url: str
    ollama_model: str
    openai_api_key: str
    openai_model: str


def make_model(s: ModelSettings) -> Model:
    """``ollama`` (local, default), ``openai`` (demos) or ``bedrock`` (AWS phase)."""
    if s.provider == "ollama":
        return OllamaModel(s.ollama_base_url, model_id=s.ollama_model)
    if s.provider == "openai":
        if not s.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required when LLM_PROVIDER=openai")
        return OpenAIModel(client_args={"api_key": s.openai_api_key}, model_id=s.openai_model)
    if s.provider == "bedrock":
        raise NotImplementedError("the bedrock provider arrives with the AWS phase")
    raise ValueError("unknown LLM_PROVIDER; use ollama, openai or bedrock")
