import pytest
from strands.models.ollama import OllamaModel
from strands.models.openai import OpenAIModel

from supplychain.orchestrator.adapters.models import ModelSettings, make_model


def settings(**kw: str) -> ModelSettings:
    base = {
        "provider": "ollama",
        "ollama_base_url": "http://localhost:11434",
        "ollama_model": "qwen2.5:3b",
        "openai_api_key": "",
        "openai_model": "gpt-4o-mini",
    }
    return ModelSettings(**(base | kw))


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
