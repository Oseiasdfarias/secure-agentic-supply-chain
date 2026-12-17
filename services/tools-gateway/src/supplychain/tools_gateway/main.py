"""Composition root: configuration → repositories → use cases → MCP server (auth on) → ASGI app."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import AnyHttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.applications import Starlette

from supplychain.security.auth.jwks import JwksTokenVerifier
from supplychain.security.auth.model import READ
from supplychain.security.auth.ports import TokenVerifier
from supplychain.security.logging_filter import install_for_service
from supplychain.security.pii.presidio_detector import PresidioDetector
from supplychain.security.pii.service import Pseudonymizer
from supplychain.security.pii.valkey_vault import ValkeyVault, ValkeyVaultSettings
from supplychain.security.pii.yaml_policy import load_policy
from supplychain.security.telemetry import TelemetrySettings, setup_tracing
from supplychain.tools_gateway.adapters.jsonl import Repositories, load_repositories
from supplychain.tools_gateway.adapters.mcp_auth import McpTokenVerifier, current_principal
from supplychain.tools_gateway.adapters.mcp_server import build_server
from supplychain.tools_gateway.adapters.memory import InMemoryReorderLog
from supplychain.tools_gateway.adapters.pii_boundary import PiiBoundaryMiddleware
from supplychain.tools_gateway.application.ports import ReorderLog
from supplychain.tools_gateway.application.use_cases import (
    FindOrdersByCustomerCpf,
    GetDeliveryDetails,
    GetInspections,
    GetItem,
    GetOrderStatus,
    GetSupplier,
    ListLowStock,
    ListOrdersByStatus,
    ListSuppliers,
    RequestReorder,
    SupplierQualitySummary,
    UseCases,
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore", env_file=".env")

    data_dir: Path = Path("data/generated")
    host: str = "127.0.0.1"
    port: int = 8101
    public_url: str = "http://localhost:8101"
    keycloak_issuer: str = "http://localhost:8180/realms/supplychain"
    keycloak_jwks_url: str = "http://localhost:8180/realms/supplychain/protocol/openid-connect/certs"
    allowed_clients: str = "analyst-client,supervisor-client"
    # DNS-rebinding protection, independent of the bind address (HOST may be 0.0.0.0 in a container)
    allowed_hosts: str = "localhost:*,127.0.0.1:*"
    # PII vault (Valkey, gateway user: may resolve pseudonyms) and data policy
    valkey_url: str = "redis://127.0.0.1:6379/0"
    valkey_username: str = "gateway"
    valkey_gateway_password: SecretStr = SecretStr("")
    vault_hmac_key: SecretStr = SecretStr("")
    vault_aes_key: SecretStr = SecretStr("")
    pseudonym_ttl_seconds: int = 2_592_000
    policy_path: Path = Path("policy/data-classification.yaml")
    # Observability (P02, ADR 0016): empty endpoint = no export
    otel_exporter_otlp_endpoint: str = ""
    otel_exporter_otlp_headers: SecretStr = SecretStr("")
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")
    trace_content: str = "off"


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def build_use_cases(repos: Repositories, reorder_log: ReorderLog) -> UseCases:
    return UseCases(
        get_item=GetItem(repos.inventory),
        list_low_stock=ListLowStock(repos.inventory),
        get_supplier=GetSupplier(repos.suppliers),
        list_suppliers=ListSuppliers(repos.suppliers),
        get_order_status=GetOrderStatus(repos.orders),
        list_orders_by_status=ListOrdersByStatus(repos.orders),
        get_inspections=GetInspections(repos.inspections),
        supplier_quality_summary=SupplierQualitySummary(repos.suppliers, repos.inspections),
        request_reorder=RequestReorder(repos.inventory, reorder_log, clock=lambda: datetime.now(UTC)),
        get_delivery_details=GetDeliveryDetails(repos.orders, repos.customers, repos.drivers),
        find_orders_by_customer_cpf=FindOrdersByCustomerCpf(repos.customers, repos.orders),
    )


@dataclass(frozen=True, slots=True)
class Gateway:
    app: Starlette
    reorder_log: ReorderLog


def make_pseudonymizer(s: Settings) -> Pseudonymizer:
    vault = ValkeyVault.connect(
        ValkeyVaultSettings(
            url=s.valkey_url,
            username=s.valkey_username,
            password=s.valkey_gateway_password.get_secret_value(),
            hmac_key_b64=s.vault_hmac_key.get_secret_value(),
            aes_key_b64=s.vault_aes_key.get_secret_value(),
            ttl_seconds=s.pseudonym_ttl_seconds,
        )
    )
    return Pseudonymizer(PresidioDetector(), vault, load_policy(s.policy_path))


def _actor() -> str | None:
    principal = current_principal()
    return principal.client_id if principal else None


def telemetry_settings(s: Settings) -> TelemetrySettings:
    return TelemetrySettings(
        endpoint=s.otel_exporter_otlp_endpoint,
        headers=s.otel_exporter_otlp_headers.get_secret_value(),
        langfuse_public_key=s.langfuse_public_key,
        langfuse_secret_key=s.langfuse_secret_key.get_secret_value(),
        content=s.trace_content,
    )


def build(
    settings: Settings | None = None,
    verifier: TokenVerifier | None = None,
    pseudonymizer: Pseudonymizer | None = None,
) -> Gateway:
    s = settings or Settings()
    install_for_service()  # no personal data in log lines (messages, args, tracebacks)
    setup_tracing("tools-gateway", telemetry_settings(s))  # MCP 2.x opens the server spans itself
    pseudonymizer = pseudonymizer or make_pseudonymizer(s)
    verifier = verifier or JwksTokenVerifier(
        s.keycloak_issuer, s.keycloak_jwks_url, frozenset(_csv(s.allowed_clients))
    )
    reorder_log = InMemoryReorderLog()
    server = build_server(
        build_use_cases(load_repositories(s.data_dir), reorder_log),
        token_verifier=McpTokenVerifier(verifier),
        middleware=[PiiBoundaryMiddleware(pseudonymizer, actor_of=_actor)],
        pseudonymizer=pseudonymizer,
        auth=AuthSettings(
            issuer_url=AnyHttpUrl(s.keycloak_issuer),
            resource_server_url=AnyHttpUrl(s.public_url),
            required_scopes=[READ],
            # client-credentials tokens carry no aud; JwksTokenVerifier checks the client allow-list
            validate_token_resource=False,
        ),
    )
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=_csv(s.allowed_hosts),
        allowed_origins=[f"http://{h}" for h in _csv(s.allowed_hosts)],
    )
    return Gateway(server.streamable_http_app(host=s.host, transport_security=security), reorder_log)


def create_app(settings: Settings | None = None) -> Starlette:
    return build(settings).app
