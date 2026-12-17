"""P06 wiring: the model is always wrapped, and the reserve is a local model or nothing."""

from strands.models.ollama import OllamaModel

from supplychain.orchestrator.adapters.resilient_model import ResilientModel
from supplychain.orchestrator.application.resilience import Breakers
from supplychain.orchestrator.main import Settings, make_resilient_model


def test_without_a_reserve_only_the_primary_is_tried():
    model = make_resilient_model(Settings(_env_file=None, ollama_fallback_model=""), Breakers())
    assert isinstance(model, ResilientModel)
    assert [name for name, _ in model._candidates] == ["qwen2.5:3b"]


def test_the_reserve_is_a_local_ollama_model():
    s = Settings(_env_file=None, llm_provider="ollama", ollama_fallback_model="aya-expanse:8b")
    model = make_resilient_model(s, Breakers())
    names = [name for name, _ in model._candidates]
    assert names == ["qwen2.5:3b", "aya-expanse:8b"]
    assert isinstance(model._candidates[1][1], OllamaModel)


def test_with_the_litellm_provider_models_come_per_question_and_routing_is_on():
    from supplychain.orchestrator.adapters.litellm_models import LiteLLMModels
    from supplychain.orchestrator.main import make_models

    s = Settings(_env_file=None, llm_provider="litellm", llm_model_alias="external")
    source, routing = make_models(s, Breakers())
    assert isinstance(source, LiteLLMModels)
    policy, preferred = routing
    assert preferred == "external"
    assert policy.local_default == "local-small"


def test_other_providers_have_no_routing():
    from supplychain.orchestrator.main import make_models

    source, routing = make_models(Settings(_env_file=None, llm_provider="ollama"), Breakers())
    assert isinstance(source, ResilientModel)
    assert routing is None
