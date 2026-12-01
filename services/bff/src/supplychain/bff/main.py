"""Composition root of the BFF: settings → Keycloak tokens, orchestrator client, vault users → API."""

from __future__ import annotations

from pathlib import Path

import httpx
from fastapi import FastAPI
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from supplychain.bff.adapters.http_api import Site, build_api
from supplychain.bff.adapters.keycloak_tokens import KeycloakTokens
from supplychain.bff.adapters.orchestrator_client import HttpOrchestrator
from supplychain.bff.application.sessions import Sessions
from supplychain.bff.application.use_cases import Chat, EraseSubject, Reveal
from supplychain.security.auth.jwks import JwksTokenVerifier
from supplychain.security.logging_filter import install_for_service
from supplychain.security.pii.valkey_vault import ValkeyVault, ValkeyVaultSettings


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore", env_file=".env")

    host: str = "127.0.0.1"
    port: int = 8000
    orchestrator_url: str = "http://127.0.0.1:8080"
    keycloak_issuer: str = "http://localhost:8180/realms/supplychain"
    keycloak_token_issuer: str = ""  # where to ask for tokens, if not the public issuer (inside compose)
    keycloak_jwks_url: str = "http://localhost:8180/realms/supplychain/protocol/openid-connect/certs"
    analyst_client_secret: SecretStr = SecretStr("")
    supervisor_client_secret: SecretStr = SecretStr("")
    llm_provider: str = "ollama"
    request_timeout: float = 600.0
    valkey_url: str = "redis://127.0.0.1:6379/0"
    valkey_bff_password: SecretStr = SecretStr("")
    valkey_eraser_password: SecretStr = SecretStr("")
    erasure_actors: str = "analyst-client,supervisor-client"  # every actor that holds pseudonyms
    vault_hmac_key: SecretStr = SecretStr("")
    vault_aes_key: SecretStr = SecretStr("")
    pseudonym_ttl_seconds: int = 2_592_000
    web_dir: Path = Path("web/dist")
    allowed_hosts: str = "localhost,127.0.0.1"  # Host header allowlist (DNS rebinding)


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or Settings()
    install_for_service()
    secrets = {
        "analyst": s.analyst_client_secret.get_secret_value(),
        "supervisor": s.supervisor_client_secret.get_secret_value(),
    }
    tokens = KeycloakTokens(httpx.Client(timeout=10), s.keycloak_token_issuer or s.keycloak_issuer, secrets)
    verifier = JwksTokenVerifier(
        s.keycloak_issuer, s.keycloak_jwks_url, frozenset({"analyst-client", "supervisor-client"})
    )

    def vault_as(username: str, password: SecretStr) -> ValkeyVault:
        return ValkeyVault.connect(
            ValkeyVaultSettings(
                url=s.valkey_url,
                username=username,
                password=password.get_secret_value(),
                hmac_key_b64=s.vault_hmac_key.get_secret_value(),
                aes_key_b64=s.vault_aes_key.get_secret_value(),
                ttl_seconds=s.pseudonym_ttl_seconds,
            )
        )

    vault = vault_as("bff", s.valkey_bff_password)  # reveal: reads encrypted values, never writes
    eraser = vault_as("eraser", s.valkey_eraser_password)  # erasure: deletes mappings, never reads a value
    actors = tuple(a.strip() for a in s.erasure_actors.split(",") if a.strip())
    orchestrator = HttpOrchestrator(httpx.Client(base_url=s.orchestrator_url, timeout=s.request_timeout))
    hosts = tuple(h.strip() for h in s.allowed_hosts.split(",") if h.strip())
    site = Site(s.llm_provider, s.web_dir, hosts)
    return build_api(
        Sessions(),
        Chat(tokens, orchestrator),
        Reveal(tokens, verifier, vault),
        site,
        erase=EraseSubject(tokens, verifier, eraser, orchestrator, actors),
    )
