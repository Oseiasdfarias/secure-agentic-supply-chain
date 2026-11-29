"""Composition root: configuration → model → Strands agent → use case → AgentCore app.

Env var names follow the AWS lab (GATEWAY_URL) so the same code runs on AgentCore Runtime.
"""

from __future__ import annotations

from pathlib import Path

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from supplychain.orchestrator.adapters.agentcore_app import build_app
from supplychain.orchestrator.adapters.models import ModelSettings, make_model
from supplychain.orchestrator.adapters.strands_agent import StrandsChatAgent
from supplychain.orchestrator.application.use_cases import AnswerQuestion
from supplychain.security.auth.jwks import JwksTokenVerifier
from supplychain.security.auth.ports import TokenVerifier
from supplychain.security.guardrails.content import LexiconContentClassifier
from supplychain.security.guardrails.injection import HeuristicInjectionDetector
from supplychain.security.guardrails.model import Direction
from supplychain.security.guardrails.pipeline import GuardrailPipeline
from supplychain.security.guardrails.steps import build_steps
from supplychain.security.guardrails.yaml_policy import load_guardrail_policy
from supplychain.security.logging_filter import install_for_service
from supplychain.security.pii.presidio_detector import PresidioDetector
from supplychain.security.pii.service import Pseudonymizer
from supplychain.security.pii.valkey_vault import ValkeyVault, ValkeyVaultSettings
from supplychain.security.pii.yaml_policy import load_policy


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore", env_file=".env")

    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-4o-mini"
    gateway_url: str = "http://127.0.0.1:8101/mcp"
    request_timeout: float = 120.0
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


def make_guardrails(s: Settings) -> tuple[GuardrailPipeline, GuardrailPipeline]:
    policy = load_guardrail_policy(s.guardrail_policy_path)
    detector, classifier = HeuristicInjectionDetector(), LexiconContentClassifier()
    inbound = build_steps(policy, Direction.INPUT, detector, classifier)
    outbound = build_steps(policy, Direction.OUTPUT, detector, classifier)
    return (
        GuardrailPipeline(inbound, policy.blocked_input_messaging),
        GuardrailPipeline(outbound, policy.blocked_outputs_messaging),
    )


def create_app(
    settings: Settings | None = None,
    verifier: TokenVerifier | None = None,
    pseudonymizer: Pseudonymizer | None = None,
) -> BedrockAgentCoreApp:
    s = settings or Settings()
    install_for_service()  # no personal data in log lines (messages, args, tracebacks)
    clients = frozenset(c.strip() for c in s.allowed_clients.split(",") if c.strip())
    verifier = verifier or JwksTokenVerifier(s.keycloak_issuer, s.keycloak_jwks_url, clients)
    model = make_model(
        ModelSettings(s.llm_provider, s.ollama_base_url, s.ollama_model, s.openai_api_key, s.openai_model)
    )
    pseudonymizer = pseudonymizer or make_pseudonymizer(s)
    inbound, outbound = make_guardrails(s)
    answer = AnswerQuestion(StrandsChatAgent(model, s.gateway_url), pseudonymizer, (inbound, outbound))
    return build_app(answer, verifier)
