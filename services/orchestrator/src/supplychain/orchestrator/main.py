"""Composition root: configuration → model → Strands agent → memory → use case → AgentCore app.

Env var names follow the AWS lab (GATEWAY_URL, MEMORY_ID) so the same code runs on AgentCore Runtime.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path

import boto3
import httpx
from bedrock_agentcore.runtime import BedrockAgentCoreApp
from botocore.config import Config
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from strands.models import Model

from supplychain.orchestrator.adapters.agentcore_app import build_app
from supplychain.orchestrator.adapters.extraction_worker import ThreadExtractionScheduler
from supplychain.orchestrator.adapters.kb_client import A2AKnowledgeBase
from supplychain.orchestrator.adapters.litellm_models import LiteLLMModels
from supplychain.orchestrator.adapters.llm_extractor import LlmMemoryExtractor
from supplychain.orchestrator.adapters.models import ModelSettings, make_model
from supplychain.orchestrator.adapters.ollama_embedder import OllamaEmbedder
from supplychain.orchestrator.adapters.resilient_model import ResilientModel
from supplychain.orchestrator.adapters.sqlite_memory import SqliteMemoryStore
from supplychain.orchestrator.adapters.strands_agent import AgentOptions, ModelSource, StrandsChatAgent
from supplychain.orchestrator.adapters.tracing import TracedAnswerQuestion
from supplychain.orchestrator.application.conversations import Conversations
from supplychain.orchestrator.application.memory import ConversationMemory, ExtractMemories, PurgeMemory
from supplychain.orchestrator.application.resilience import Backoff, Breakers, CircuitBreaker
from supplychain.orchestrator.application.use_cases import AnswerQuestion
from supplychain.security.auth.jwks import JwksTokenVerifier
from supplychain.security.auth.person import PersonAssertions
from supplychain.security.auth.ports import TokenVerifier
from supplychain.security.budget import (
    DEFAULT_MAX_SECONDS,
    DEFAULT_MAX_TOKENS,
    DEFAULT_MAX_TOOL_CALLS,
    RequestBudget,
)
from supplychain.security.guardrails.bedrock_judge import BedrockGuardrailJudge
from supplychain.security.guardrails.content import ContentClassifier, LexiconContentClassifier
from supplychain.security.guardrails.injection import HeuristicInjectionDetector, InjectionDetector
from supplychain.security.guardrails.judge import Judge, compose
from supplychain.security.guardrails.model import Direction
from supplychain.security.guardrails.ollama_judge import OllamaJudge
from supplychain.security.guardrails.pipeline import GuardrailPipeline
from supplychain.security.guardrails.steps import THRESHOLDS, build_steps
from supplychain.security.guardrails.yaml_policy import load_guardrail_policy
from supplychain.security.logging_filter import install_for_service
from supplychain.security.pii.presidio_detector import PresidioDetector
from supplychain.security.pii.service import Pseudonymizer
from supplychain.security.pii.valkey_vault import ValkeyVault, ValkeyVaultSettings
from supplychain.security.pii.yaml_policy import load_policy
from supplychain.security.routing import ModelRoutingPolicy, load_routing
from supplychain.security.telemetry import TelemetrySettings, setup_tracing


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore", env_file=".env")

    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-4o-mini"
    # Bedrock (P10, ADR 0025): LLM_PROVIDER=bedrock with an inference profile id; credentials from the
    # runtime's role (AgentCore) or the usual AWS chain, never from .env
    bedrock_model_id: str = ""
    aws_region: str = ""
    gateway_url: str = "http://127.0.0.1:8101/mcp"
    request_timeout: float = 120.0
    host: str = "127.0.0.1"  # 0.0.0.0 inside the container (its network has no route out)
    port: int = 8080
    keycloak_issuer: str = "http://localhost:8180/realms/supplychain"
    keycloak_jwks_url: str = "http://localhost:8180/realms/supplychain/protocol/openid-connect/certs"
    allowed_clients: str = "analyst-client,supervisor-client"
    # PII vault (Valkey, orchestrator user: may tokenize, can never read real values back)
    valkey_url: str = "redis://127.0.0.1:6379/0"
    valkey_username: str = "orchestrator"
    valkey_orchestrator_password: SecretStr = SecretStr("")
    vault_hmac_key: SecretStr = SecretStr("")
    vault_aes_key: SecretStr = SecretStr("")
    pseudonym_ttl_seconds: int = 2_592_000
    policy_path: Path = Path("policy/data-classification.yaml")
    guardrail_policy_path: Path = Path("policy/guardrail.yaml")
    # model-based guardrails (P03, ADR 0015): off | model | cascade | cascade-gray, judged by a local model
    guardrail_judge: str = "off"
    guardrail_judge_model: str = "qwen2.5:3b"
    guardrail_judge_timeout: float = 30.0  # past it the heuristics decide alone (never fail open)
    # who judges (P10, ADR 0025): the local model, or Bedrock Guardrails (ApplyGuardrail), same ports
    guardrail_judge_backend: str = "ollama"
    bedrock_guardrail_id: str = ""
    bedrock_guardrail_version: str = "DRAFT"
    # Memory (lab challenge E): an empty MEMORY_ID turns it off, like an orchestrator without one
    memory_id: str = "supply_chain_memory"
    memory_db_path: Path = Path(".data/memory.sqlite3")
    memory_event_expiry_days: int = 30  # = the pseudonym TTL: an expired event leaves no reversible token
    memory_extraction_delay_seconds: float = 5.0
    # P08 (ADR 0024): record embeddings on Ollama, for recall by meaning and consolidation; "" = words only
    memory_embedding_model: str = "bge-m3"
    # ADR 0026: verifies the BFF's statement of who is asking; memory and conversations belong to that person
    person_assertion_key: SecretStr = SecretStr("")
    # Knowledge base (lab challenge D): the kb-specialist's A2A URL (KB_SPECIALIST_RUNTIME_ARN in the lab);
    # empty turns delegation off
    kb_specialist_url: str = "http://127.0.0.1:9000/"
    # Observability (P02, ADR 0016): OTLP/HTTP endpoint (Langfuse: http://localhost:3100/api/public/otel);
    # empty = no export. TRACE_CONTENT=off keeps message text out of spans; pseudonymized lets it in.
    otel_exporter_otlp_endpoint: str = ""
    otel_exporter_otlp_headers: SecretStr = SecretStr("")
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")
    trace_content: str = "off"
    # Request budget (P05, ADR 0017, OWASP LLM10): per question, across the whole agent loop
    budget_max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS
    budget_max_tokens: int = DEFAULT_MAX_TOKENS
    budget_max_seconds: float = DEFAULT_MAX_SECONDS
    # Resilience (P06, ADR 0020): retries with full jitter for transient failures only, a breaker per
    # dependency, and a local reserve model (empty: none). An external reserve waits for P11's routing.
    retry_attempts: int = 3
    retry_base_seconds: float = 0.5
    retry_cap_seconds: float = 4.0
    breaker_failures: int = 5
    breaker_reset_seconds: float = 30.0
    ollama_fallback_model: str = ""
    # Model gateway (P11, ADR 0021): LLM_PROVIDER=litellm sends every call to the LiteLLM proxy, by alias.
    # LLM_MODEL_ALIAS is the preferred one; a conversation with confidential data is routed to a local one.
    litellm_url: str = "http://127.0.0.1:4000"
    litellm_master_key: SecretStr = SecretStr("")
    llm_model_alias: str = "local-small"


def model_settings(s: Settings) -> ModelSettings:
    return ModelSettings(
        s.llm_provider,
        s.ollama_base_url,
        s.ollama_model,
        s.openai_api_key,
        s.openai_model,
        s.request_timeout,
        s.bedrock_model_id,
        s.aws_region,
    )


def primary_model_name(s: Settings) -> str:
    names = {"ollama": s.ollama_model, "bedrock": s.bedrock_model_id}
    return names.get(s.llm_provider, s.openai_model)


def backoff_of(s: Settings) -> Backoff:
    return Backoff(s.retry_attempts, s.retry_base_seconds, s.retry_cap_seconds)


def breakers_of(s: Settings) -> Breakers:
    return Breakers(lambda: CircuitBreaker(s.breaker_failures, s.breaker_reset_seconds))


def make_resilient_model(s: Settings, breakers: Breakers) -> ResilientModel:
    """The configured model, retried; the reserve is always local, so no data leaves for a fallback."""
    primary = (primary_model_name(s), make_model(model_settings(s)))
    fallback = None
    if s.ollama_fallback_model:
        local = replace(model_settings(s), provider="ollama", ollama_model=s.ollama_fallback_model)
        fallback = (s.ollama_fallback_model, make_model(local))
    return ResilientModel(primary, fallback, backoff_of(s), breakers)


def make_models(
    s: Settings, breakers: Breakers
) -> tuple[Model | ModelSource, tuple[ModelRoutingPolicy, str] | None]:
    """The model(s) and, through the LiteLLM proxy, the routing by data classification (P11)."""
    if s.llm_provider != "litellm":
        return make_resilient_model(s, breakers), None
    routing = load_routing(s.policy_path)
    source = LiteLLMModels(
        s.litellm_url,
        s.litellm_master_key,
        s.request_timeout,
        backoff_of(s),
        breakers,
        default_alias=routing.local_default,
    )
    return source, (routing, s.llm_model_alias)


def make_pseudonymizer(s: Settings) -> Pseudonymizer:
    vault = ValkeyVault.connect(
        ValkeyVaultSettings(
            url=s.valkey_url,
            username=s.valkey_username,
            password=s.valkey_orchestrator_password.get_secret_value(),
            hmac_key_b64=s.vault_hmac_key.get_secret_value(),
            aes_key_b64=s.vault_aes_key.get_secret_value(),
            ttl_seconds=s.pseudonym_ttl_seconds,
        )
    )
    return Pseudonymizer(PresidioDetector(), vault, load_policy(s.policy_path))


def judges_of(s: Settings) -> dict[Direction, Judge | None]:
    """The judge per direction: Bedrock's filters depend on the source (INPUT/OUTPUT), a local one not."""
    if s.guardrail_judge == "off":
        return dict.fromkeys(Direction, None)
    if s.guardrail_judge_backend == "bedrock":
        if not s.bedrock_guardrail_id:
            raise ValueError("BEDROCK_GUARDRAIL_ID is required when GUARDRAIL_JUDGE_BACKEND=bedrock")
        config = Config(read_timeout=s.guardrail_judge_timeout, retries={"total_max_attempts": 1})
        client = boto3.Session().client("bedrock-runtime", region_name=s.aws_region or None, config=config)
        version = s.bedrock_guardrail_version
        return {d: BedrockGuardrailJudge(client, s.bedrock_guardrail_id, version, d.name) for d in Direction}
    if s.guardrail_judge_backend != "ollama":
        raise ValueError("unknown GUARDRAIL_JUDGE_BACKEND; use ollama or bedrock")
    local = OllamaJudge(
        httpx.Client(base_url=s.ollama_base_url, timeout=s.guardrail_judge_timeout), s.guardrail_judge_model
    )
    return dict.fromkeys(Direction, local)


def make_guardrails(s: Settings) -> tuple[GuardrailPipeline, GuardrailPipeline]:
    policy = load_guardrail_policy(s.guardrail_policy_path)
    block_at = THRESHOLDS[policy.prompt_attack_strength]
    judges = judges_of(s)

    def ports(d: Direction) -> tuple[InjectionDetector, ContentClassifier]:
        cheap, lexicon = HeuristicInjectionDetector(), LexiconContentClassifier()
        return compose(s.guardrail_judge, judges[d], cheap, lexicon, block_at)

    inbound = build_steps(policy, Direction.INPUT, *ports(Direction.INPUT))
    outbound = build_steps(policy, Direction.OUTPUT, *ports(Direction.OUTPUT))
    return (
        GuardrailPipeline(inbound, policy.blocked_input_messaging),
        GuardrailPipeline(outbound, policy.blocked_outputs_messaging),
    )


def memory_embedder(s: Settings) -> tuple[OllamaEmbedder | None, str]:
    if not s.memory_embedding_model:
        return None, ""
    client = httpx.Client(base_url=s.ollama_base_url, timeout=30)  # memory is local: always Ollama
    return OllamaEmbedder(client, s.memory_embedding_model), s.memory_embedding_model


@dataclass(frozen=True)
class _Memory:
    """Everything built on the memory store; all None when memory is off."""

    recall: ConversationMemory | None = None
    scheduler: ThreadExtractionScheduler | None = None
    purge: PurgeMemory | None = None
    conversations: Conversations | None = None


def make_memory(
    s: Settings, model: Model, pseudonymizer: Pseudonymizer, outbound: GuardrailPipeline
) -> _Memory:
    if not s.memory_id:
        return _Memory()
    embedder, name = memory_embedder(s)
    store = SqliteMemoryStore(
        s.memory_db_path,
        s.memory_id,
        timedelta(days=s.memory_event_expiry_days),
        embedder=embedder,
        embedder_name=name,
    )
    store.purge_expired()
    extract = ExtractMemories(store, LlmMemoryExtractor(model), pseudonymizer, outbound)
    scheduler = ThreadExtractionScheduler(extract, s.memory_extraction_delay_seconds)
    epoch = pseudonymizer.vault_epoch
    return _Memory(
        ConversationMemory(store, scheduler, vault_epoch=epoch),
        scheduler,
        PurgeMemory(store),
        Conversations(store, pseudonymizer, epoch),
    )


def telemetry_settings(s: Settings) -> TelemetrySettings:
    return TelemetrySettings(
        endpoint=s.otel_exporter_otlp_endpoint,
        headers=s.otel_exporter_otlp_headers.get_secret_value(),
        langfuse_public_key=s.langfuse_public_key,
        langfuse_secret_key=s.langfuse_secret_key.get_secret_value(),
        content=s.trace_content,
    )


def create_app(
    settings: Settings | None = None,
    verifier: TokenVerifier | None = None,
    pseudonymizer: Pseudonymizer | None = None,
) -> BedrockAgentCoreApp:
    s = settings or Settings()
    parts = _build(s, verifier, pseudonymizer)
    key = s.person_assertion_key.get_secret_value()
    people = PersonAssertions(key) if key else None  # without the key no person is ever accepted
    app = build_app(parts.answer, parts.verifier, parts.memory.purge, parts.memory.conversations, people)
    app.state.memory_scheduler = parts.memory.scheduler  # tests flush pending extractions; shutdown could too
    return app


@dataclass(frozen=True)
class _Parts:
    answer: AnswerQuestion
    verifier: TokenVerifier
    memory: _Memory


def _build(s: Settings, verifier: TokenVerifier | None, pseudonymizer: Pseudonymizer | None) -> _Parts:
    """The answer pipeline, shared by the HTTP app and the queue worker (P12)."""
    install_for_service()  # no personal data in log lines (messages, args, tracebacks)
    setup_tracing("orchestrator", telemetry_settings(s))  # no-op without an endpoint
    clients = frozenset(c.strip() for c in s.allowed_clients.split(",") if c.strip())
    verifier = verifier or JwksTokenVerifier(s.keycloak_issuer, s.keycloak_jwks_url, clients)
    breakers = breakers_of(s)  # one per dependency, shared by every request of this process
    models, routing = make_models(s, breakers)
    # memory extraction reads whole conversations. With litellm it is pinned to the local default alias; with
    # one provider (ollama, openai, bedrock) it uses that one, which already saw the same pseudonymized turns
    extractor = models if isinstance(models, Model) else models.for_context("", "memory-extractor")
    pseudonymizer = pseudonymizer or make_pseudonymizer(s)
    inbound, outbound = make_guardrails(s)
    memory = make_memory(s, extractor, pseudonymizer, outbound)
    kb = A2AKnowledgeBase(s.kb_specialist_url, timeout=s.request_timeout) if s.kb_specialist_url else None
    budget = RequestBudget(s.budget_max_tool_calls, s.budget_max_tokens, s.budget_max_seconds)
    options = AgentOptions(budget=budget, backoff=backoff_of(s), breakers=breakers)
    agent = StrandsChatAgent(models, s.gateway_url, knowledge_base=kb, options=options)
    answer = AnswerQuestion(agent, pseudonymizer, (inbound, outbound), memory=memory.recall, routing=routing)
    return _Parts(answer, verifier, memory)


def build_answer(s: Settings) -> tuple[TracedAnswerQuestion, TokenVerifier]:
    """For the worker: the traced use case and the token verifier."""
    parts = _build(s, None, None)
    return TracedAnswerQuestion(parts.answer), parts.verifier
