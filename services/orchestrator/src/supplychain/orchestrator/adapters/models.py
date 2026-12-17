"""Model factory (Strategy): the LLM is chosen by configuration, never hard-coded."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from botocore.config import Config
from pydantic import SecretStr
from strands.models import Model
from strands.models.bedrock import BedrockModel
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
    bedrock_model_id: str = ""  # P10: an inference profile id, e.g. us.<vendor>.<model>; no default to guess
    aws_region: str = ""  # empty: the session's or AWS_REGION


def make_model(s: ModelSettings, *, boto_session: Any = None) -> Model:
    """``ollama`` (local, default), ``openai`` (demos) or ``bedrock`` (AWS, P10). ``boto_session`` is a test
    seam: the Bedrock tests pass a session with fake credentials and stub every call."""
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
        return _bedrock(s, boto_session)
    raise ValueError("unknown LLM_PROVIDER; use ollama, openai or bedrock")


def _bedrock(s: ModelSettings, boto_session: Any) -> BedrockModel:
    if not s.bedrock_model_id:
        raise ValueError("BEDROCK_MODEL_ID is required when LLM_PROVIDER=bedrock")
    # one attempt: retries with jitter and the breaker live in the resilience layer (P06, ADR 0020)
    config = Config(read_timeout=s.request_timeout, connect_timeout=10, retries={"total_max_attempts": 1})
    region = None if boto_session is not None else (s.aws_region or None)
    return BedrockModel(
        boto_session=boto_session, region_name=region, boto_client_config=config, model_id=s.bedrock_model_id
    )
