"""Composition root of the BFF: settings → Keycloak tokens, orchestrator client, vault users → API."""

from __future__ import annotations

from pathlib import Path

import httpx
from fastapi import FastAPI
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from supplychain.bff.adapters.gateway_approvals import HttpApprovals
from supplychain.bff.adapters.http_api import Features, People, Site, build_api
from supplychain.bff.adapters.keycloak_directory import KeycloakDirectory
from supplychain.bff.adapters.keycloak_login import KeycloakLogin, PanelClient
from supplychain.bff.adapters.keycloak_tokens import KeycloakTokens
from supplychain.bff.adapters.orchestrator_client import HttpOrchestrator
from supplychain.bff.application.approvals import DecideApproval, ListApprovals
from supplychain.bff.application.conversations import SavedConversations
from supplychain.bff.application.login import Login
from supplychain.bff.application.people import ManagePeople
from supplychain.bff.application.sessions import Sessions
from supplychain.bff.application.use_cases import Chat, EraseSubject, Reveal
from supplychain.security.auth.jwks import JwksTokenVerifier
from supplychain.security.auth.person import PersonAssertions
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
    # Sign-in of people (P04): the panel's OIDC client, where Keycloak returns the browser, the gateway's
    # approval routes, and the dev-only persona picker (off: everyone signs in)
    panel_client_id: str = "panel"
    panel_client_secret: SecretStr = SecretStr("")
    panel_url: str = "http://localhost:8000"  # the panel's origin: Keycloak sends the browser back here
    approvals_url: str = "http://127.0.0.1:8101"  # the tools-gateway, its plain HTTP routes (not /mcp)
    allow_persona_picker: bool = False
    # ADR 0026: signs who is asking for the orchestrator (the same key there), and the service account that
    # manages operators in Keycloak for the panel's administrators
    person_assertion_key: SecretStr = SecretStr("")
    panel_admin_client_id: str = "panel-admin"
    panel_admin_client_secret: SecretStr = SecretStr("")
    llm_provider: str = "ollama"
    # not REQUEST_TIMEOUT: in the shared .env that name is the orchestrator's model-call timeout (120 s).
    # The BFF must wait longer than the orchestrator's whole request budget (300 s).
    orchestrator_timeout: float = 330.0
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
    orchestrator = HttpOrchestrator(
        httpx.Client(base_url=s.orchestrator_url, timeout=s.orchestrator_timeout),
        PersonAssertions(s.person_assertion_key.get_secret_value()),  # refuses to start without a key
    )
    directory = KeycloakDirectory(
        httpx.Client(timeout=10),
        s.keycloak_token_issuer or s.keycloak_issuer,
        s.panel_admin_client_id,
        s.panel_admin_client_secret.get_secret_value(),
    )
    hosts = tuple(h.strip() for h in s.allowed_hosts.split(",") if h.strip())
    site = Site(s.llm_provider, s.web_dir, hosts, persona_picker=s.allow_persona_picker)
    sessions = Sessions()
    return build_api(
        sessions,
        Chat(tokens, orchestrator),
        Reveal(tokens, verifier, vault),
        site,
        Features(
            erase=EraseSubject(tokens, verifier, eraser, orchestrator, actors),
            people=_people(s, sessions),
            conversations=SavedConversations(tokens, orchestrator),
            manage=ManagePeople(directory, sessions),
        ),
    )


def _people(s: Settings, sessions: Sessions) -> People:
    idp = KeycloakLogin(
        httpx.Client(timeout=10),
        s.keycloak_issuer,
        s.keycloak_token_issuer,
        PanelClient(
            s.panel_client_id,
            s.panel_client_secret.get_secret_value(),
            f"{s.panel_url.rstrip('/')}/api/callback",
        ),
    )
    people = JwksTokenVerifier(s.keycloak_issuer, s.keycloak_jwks_url, frozenset({s.panel_client_id}))
    login = Login(idp, people, sessions)
    gateway = HttpApprovals(httpx.Client(base_url=s.approvals_url, timeout=10))
    return People(login, ListApprovals(login, gateway), DecideApproval(login, gateway))
