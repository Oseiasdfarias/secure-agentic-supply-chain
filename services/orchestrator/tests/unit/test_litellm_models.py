"""P11: through the LiteLLM proxy, each question gets the alias routing chose, billed to who asked."""

from pydantic import SecretStr
from strands.models.openai import OpenAIModel

from supplychain.orchestrator.adapters.litellm_models import LiteLLMModels
from supplychain.orchestrator.adapters.resilient_model import ResilientModel
from supplychain.orchestrator.application.resilience import Backoff, Breakers


def models() -> LiteLLMModels:
    return LiteLLMModels(
        "http://127.0.0.1:4000", SecretStr("sk-x"), 120.0, Backoff(), Breakers(), default_alias="local-small"
    )


def test_the_alias_and_the_persona_reach_the_proxy():
    model = models().for_context("local-large", "supervisor-client")
    assert isinstance(model, ResilientModel)
    [(name, inner)] = model._candidates
    assert name == "litellm:local-large"
    assert isinstance(inner, OpenAIModel)
    assert inner.get_config()["model_id"] == "local-large"
    assert inner.get_config()["params"] == {"user": "supervisor-client"}


def test_no_alias_means_the_default_and_models_are_reused():
    m = models()
    assert m.for_context("", "a") is m.for_context("local-small", "a")
    assert m.for_context("local-small", "a") is not m.for_context("local-small", "b")
