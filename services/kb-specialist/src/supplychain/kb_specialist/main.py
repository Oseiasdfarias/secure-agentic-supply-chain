"""Composition root of the kb-specialist: settings → embeddings + OpenSearch → search → Strands agent →
A2A server (port 9000, agent card at /.well-known/agent-card.json) behind the JWT middleware.

Env var names follow the lab (KNOWLEDGE_BASE_ID); the same container runs on AgentCore Runtime with A2A.
"""

from __future__ import annotations

from pathlib import Path

import httpx
from a2a.types import AgentSkill
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from spacy.lang.pt.stop_words import STOP_WORDS
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from strands import Agent
from strands.multiagent.a2a import A2AServer

from supplychain.kb_specialist.adapters.llm_reranker import OllamaListwiseReranker
from supplychain.kb_specialist.adapters.models import ModelSettings, make_model
from supplychain.kb_specialist.adapters.ollama_embedder import OllamaEmbedder
from supplychain.kb_specialist.adapters.opensearch_store import OpenSearchVectorStore
from supplychain.kb_specialist.adapters.strands_specialist import make_specialist
from supplychain.kb_specialist.application.ingest import IngestDocuments
from supplychain.kb_specialist.application.masking import PlausibleNames
from supplychain.kb_specialist.application.search import SearchKnowledgeBase
from supplychain.security.auth.jwks import JwksTokenVerifier
from supplychain.security.auth.middleware import BearerAuthMiddleware
from supplychain.security.auth.ports import TokenVerifier
from supplychain.security.guardrails.content import LexiconContentClassifier
from supplychain.security.guardrails.injection import HeuristicInjectionDetector
from supplychain.security.guardrails.model import Direction
from supplychain.security.guardrails.pipeline import GuardrailPipeline
from supplychain.security.guardrails.steps import build_steps
from supplychain.security.guardrails.yaml_policy import load_guardrail_policy
from supplychain.security.logging_filter import install_for_service
from supplychain.security.pii.model import PiiType
from supplychain.security.pii.policy import Action, DataPolicy
from supplychain.security.pii.presidio_detector import PresidioDetector
from supplychain.security.pii.service import Pseudonymizer
from supplychain.security.pii.vaults import InMemoryVault
from supplychain.security.telemetry import TelemetrySettings, TraceContextMiddleware, setup_tracing

PUBLIC_PATHS = ("/.well-known/agent-card.json", "/ping")
SKILL = AgentSkill(
    id="search_knowledge_base",
    name="Search company documents",
    description="Answers questions about Rota Sul Logística's policies, procedures and contracts.",
    tags=["knowledge-base", "rag"],
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore", env_file=".env")

    knowledge_base_id: str = "bedrock-knowledge-base-index"  # the lab's index name
    opensearch_url: str = "http://127.0.0.1:9200"
    embedding_model: str = "bge-m3"
    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-4o-mini"
    request_timeout: float = 120.0
    host: str = "127.0.0.1"
    port: int = 9000
    public_url: str = "http://127.0.0.1:9000/"
    keycloak_issuer: str = "http://localhost:8180/realms/supplychain"
    keycloak_jwks_url: str = "http://localhost:8180/realms/supplychain/protocol/openid-connect/certs"
    allowed_clients: str = "analyst-client,supervisor-client"
    guardrail_policy_path: Path = Path("policy/guardrail.yaml")
    kb_documents_path: Path = Path("data/kb")
    # Retrieval (P09, ADR 0023): BM25 fused with k-NN by RRF; the LLM reranker is opt-in (latency on CPU)
    kb_hybrid: bool = True
    kb_reranker: str = ""  # "" (off) or "llm": a listwise rerank by the local chat model
    kb_reranker_model: str = ""  # empty: the chat model (OLLAMA_MODEL)
    # Observability (P02, ADR 0016): empty endpoint = no export
    otel_exporter_otlp_endpoint: str = ""
    otel_exporter_otlp_headers: SecretStr = SecretStr("")
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")
    trace_content: str = "off"


def output_guardrail(s: Settings) -> GuardrailPipeline:
    policy = load_guardrail_policy(s.guardrail_policy_path)
    steps = build_steps(policy, Direction.OUTPUT, HeuristicInjectionDetector(), LexiconContentClassifier())
    return GuardrailPipeline(steps, policy.blocked_outputs_messaging)


def store_and_embedder(s: Settings) -> tuple[OpenSearchVectorStore, OllamaEmbedder]:
    store = OpenSearchVectorStore(httpx.Client(base_url=s.opensearch_url, timeout=30), s.knowledge_base_id)
    embedder = OllamaEmbedder(
        httpx.Client(base_url=s.ollama_base_url, timeout=s.request_timeout), s.embedding_model
    )
    return store, embedder


def ingest(s: Settings) -> int:
    """The local "data source sync": every type of personal data is masked before indexing."""
    store, embedder = store_and_embedder(s)
    masking = Pseudonymizer(
        PlausibleNames(PresidioDetector(), frozenset(STOP_WORDS)),
        InMemoryVault(),
        DataPolicy(dict.fromkeys(PiiType, Action.MASK)),
    )

    def mask(text: str) -> str:
        return masking.pseudonymize(text, "kb-ingest").text

    return IngestDocuments(embedder, store, mask, output_guardrail(s))(s.kb_documents_path)


async def ping(request: Request) -> JSONResponse:
    return JSONResponse({"status": "Healthy"})


def telemetry_settings(s: Settings) -> TelemetrySettings:
    return TelemetrySettings(
        endpoint=s.otel_exporter_otlp_endpoint,
        headers=s.otel_exporter_otlp_headers.get_secret_value(),
        langfuse_public_key=s.langfuse_public_key,
        langfuse_secret_key=s.langfuse_secret_key.get_secret_value(),
        content=s.trace_content,
    )


def search_of(s: Settings, store: OpenSearchVectorStore, embedder: OllamaEmbedder) -> SearchKnowledgeBase:
    reranker = None
    if s.kb_reranker == "llm":
        client = httpx.Client(base_url=s.ollama_base_url, timeout=s.request_timeout)
        reranker = OllamaListwiseReranker(client, s.kb_reranker_model or s.ollama_model)
    elif s.kb_reranker:
        raise ValueError(f"unknown KB_RERANKER {s.kb_reranker!r}: use '' or 'llm'")
    return SearchKnowledgeBase(
        embedder, store, output_guardrail(s), keywords=store if s.kb_hybrid else None, reranker=reranker
    )


def create_app(settings: Settings | None = None, verifier: TokenVerifier | None = None) -> Starlette:
    s = settings or Settings()
    install_for_service()
    setup_tracing("kb-specialist", telemetry_settings(s))  # no-op without an endpoint
    clients = frozenset(c.strip() for c in s.allowed_clients.split(",") if c.strip())
    verifier = verifier or JwksTokenVerifier(s.keycloak_issuer, s.keycloak_jwks_url, clients)
    store, embedder = store_and_embedder(s)
    search = search_of(s, store, embedder)
    model = make_model(
        ModelSettings(
            s.llm_provider,
            s.ollama_base_url,
            s.ollama_model,
            s.openai_api_key,
            s.openai_model,
            s.request_timeout,
        )
    )

    def agent_factory(context_id: str) -> Agent:  # one agent per A2A context: no shared history
        agent = make_specialist(model, search)
        agent.name = "kb_specialist"
        agent.description = SKILL.description
        return agent

    server = A2AServer(
        agent_factory=agent_factory,
        host=s.host,
        port=s.port,
        http_url=s.public_url,
        skills=[SKILL],
        serve_at_root=True,
    )
    app = server.to_starlette_app()
    app.add_route("/ping", ping)
    app.add_middleware(
        BearerAuthMiddleware, verifier=verifier, protected_paths=None, public_paths=PUBLIC_PATHS
    )
    app.add_middleware(TraceContextMiddleware, span_name="a2a.request")  # outermost: joins the caller's trace
    return app
