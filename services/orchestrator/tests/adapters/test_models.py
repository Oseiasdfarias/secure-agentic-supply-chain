import boto3
import pytest
from botocore.stub import Stubber
from pydantic import SecretStr
from strands import Agent
from strands.models.bedrock import BedrockModel
from strands.models.ollama import OllamaModel
from strands.models.openai import OpenAIModel
from strands.types.exceptions import ModelThrottledException

from supplychain.orchestrator.adapters.models import ModelSettings, make_model
from supplychain.orchestrator.application.resilience import is_transient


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


def offline_session() -> boto3.Session:
    # fake credentials: Stubber answers every call, nothing leaves the machine
    return boto3.Session(region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test")


def bedrock(**kw: object):
    s = settings(provider="bedrock", bedrock_model_id="us.example.model-v1:0", **kw)
    return make_model(s, boto_session=offline_session())


def test_bedrock_requires_a_model_id():
    with pytest.raises(ValueError, match="BEDROCK_MODEL_ID is required"):
        make_model(settings(provider="bedrock"), boto_session=offline_session())


def test_bedrock_model_and_client_settings():
    model = bedrock(request_timeout=42.0)
    assert isinstance(model, BedrockModel)
    assert model.config["model_id"] == "us.example.model-v1:0"
    assert model.client.meta.region_name == "us-east-1"
    assert model.client.meta.config.read_timeout == 42.0
    # retries are the resilience layer's job (P06): one attempt here, or they would multiply
    assert model.client.meta.config.retries["total_max_attempts"] == 1


def test_bedrock_region_from_settings_without_a_session():
    model = make_model(settings(provider="bedrock", bedrock_model_id="m", aws_region="sa-east-1"))
    assert model.client.meta.region_name == "sa-east-1"


def test_bedrock_answers_through_converse_offline():
    model = bedrock()
    model.update_config(streaming=False)
    reply = {
        "output": {"message": {"role": "assistant", "content": [{"text": "8 unidades do SKU-0013"}]}},
        "stopReason": "end_turn",
        "usage": {"inputTokens": 12, "outputTokens": 6, "totalTokens": 18},
        "metrics": {"latencyMs": 5},
    }
    with Stubber(model.client) as stub:
        stub.add_response("converse", reply)
        answer = Agent(model=model, callback_handler=None)("quanto tem do SKU-0013?")
        stub.assert_no_pending_responses()
    assert str(answer).strip() == "8 unidades do SKU-0013"


def test_bedrock_throttling_surfaces_for_the_resilience_layer():
    model = bedrock()
    model.update_config(streaming=False)
    with Stubber(model.client) as stub:
        stub.add_client_error("converse", "ThrottlingException", http_status_code=429)
        with pytest.raises(ModelThrottledException) as caught:
            Agent(model=model, callback_handler=None, retry_strategy=None)("oi")  # as in production
    assert is_transient(caught.value)  # so ResilientModel retries it with jitter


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
