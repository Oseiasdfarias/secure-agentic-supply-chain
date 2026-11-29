import pytest
from pydantic import SecretStr
from strands.models.ollama import OllamaModel
from strands.models.openai import OpenAIModel

from supplychain.orchestrator.adapters.models import ModelSettings, make_model


def settings(**kw: object) -> ModelSettings:
    values: dict[str, object] = {
        "provider": "ollama",
        "ollama_base_url": "http://localhost:11434",
        "ollama_model": "qwen2.5:3b",
        "openai_api_key": "",
        "openai_model": "gpt-4o-mini",
    } | kw
    values["openai_api_key"] = SecretStr(str(values["openai_api_key"]))
    return ModelSettings(**values)  # type: ignore[arg-type]


def test_ollama():
    assert isinstance(make_model(settings()), OllamaModel)


def test_openai_requires_key():
    with pytest.raises(ValueError, match="OPENAI_API_KEY is required"):
        make_model(settings(provider="openai"))


def test_openai_with_key():
    assert isinstance(make_model(settings(provider="openai", openai_api_key="sk-test-not-real")), OpenAIModel)


def test_bedrock_is_planned():
    with pytest.raises(NotImplementedError, match="AWS phase"):
        make_model(settings(provider="bedrock"))


def test_unknown_provider():
    with pytest.raises(ValueError, match="unknown LLM_PROVIDER"):
        make_model(settings(provider="gpt5-local"))


def test_request_timeout_reaches_the_clients():
    ollama = make_model(settings(request_timeout=12.5))
    assert ollama.client_args == {"timeout": 12.5}
    openai = make_model(settings(provider="openai", openai_api_key="sk-test-not-real", request_timeout=12.5))
    assert openai.client_args["timeout"] == 12.5


def test_model_settings_repr_hides_the_key():
    assert "sk-test-not-real" not in repr(settings(openai_api_key="sk-test-not-real"))
