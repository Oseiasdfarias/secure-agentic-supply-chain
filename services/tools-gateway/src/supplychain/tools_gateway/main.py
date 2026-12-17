"""Composition root: configuration → repositories → use cases → MCP server (auth on) → ASGI app."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import redis
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import AnyHttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.applications import Starlette

from supplychain.domain.approval import APPROVAL_TTL
from supplychain.security.auth.jwks import JwksTokenVerifier
from supplychain.security.auth.model import READ
from supplychain.security.auth.ports import TokenVerifier
from supplychain.security.idempotency import (
    IdempotencyStore,
    InMemoryIdempotencyStore,
    ValkeyIdempotencyStore,
)
from supplychain.security.logging_filter import install_for_service
from supplychain.security.pii.presidio_detector import PresidioDetector
from supplychain.security.pii.service import Pseudonymizer
from supplychain.security.pii.valkey_vault import ValkeyVault, ValkeyVaultSettings
from supplychain.security.pii.yaml_policy import load_policy
from supplychain.security.telemetry import TelemetrySettings, setup_tracing
from supplychain.tools_gateway.adapters.approval_routes import approval_routes
from supplychain.tools_gateway.adapters.jsonl import Repositories, load_repositories
from supplychain.tools_gateway.adapters.mcp_auth import McpTokenVerifier, current_principal
from supplychain.tools_gateway.adapters.mcp_server import build_server
from supplychain.tools_gateway.adapters.memory import InMemoryPendingActions, InMemoryReorderLog
from supplychain.tools_gateway.adapters.pii_boundary import PiiBoundaryMiddleware
from supplychain.tools_gateway.adapters.valkey_pending import ValkeyPendingActions
from supplychain.tools_gateway.application.ports import PendingActions, ReorderLog
from supplychain.tools_gateway.application.use_cases import (
    DecideAction,
    FindOrdersByCustomerCpf,
    GetDeliveryDetails,
    GetInspections,
    GetItem,
    GetOrderStatus,
    GetSupplier,
    ListLowStock,
    ListOrdersByStatus,
    ListPending,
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
    # Human approval (P04, ADR 0018): only a person's token from the panel's login client
    approval_clients: str = "panel"
    approval_store: str = "memory"  # memory | valkey
    approval_ttl_seconds: int = 86_400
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


def _now() -> datetime:
    return datetime.now(UTC)


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def build_use_cases(
    repos: Repositories,
    actions: PendingActions,
    approval_ttl: timedelta = APPROVAL_TTL,
    idempotency: IdempotencyStore | None = None,
) -> UseCases:
    return UseCases(
        get_item=GetItem(repos.inventory),
        list_low_stock=ListLowStock(repos.inventory),
        get_supplier=GetSupplier(repos.suppliers),
        list_suppliers=ListSuppliers(repos.suppliers),
        get_order_status=GetOrderStatus(repos.orders),
        list_orders_by_status=ListOrdersByStatus(repos.orders),
        get_inspections=GetInspections(repos.inspections),
        supplier_quality_summary=SupplierQualitySummary(repos.suppliers, repos.inspections),
        request_reorder=RequestReorder(
            repos.inventory, actions, clock=_now, ttl=approval_ttl, idempotency=idempotency
        ),
        get_delivery_details=GetDeliveryDetails(repos.orders, repos.customers, repos.drivers),
        find_orders_by_customer_cpf=FindOrdersByCustomerCpf(repos.customers, repos.orders),
    )


@dataclass(frozen=True, slots=True)
class Gateway:
    app: Starlette
    reorder_log: ReorderLog
    approvals: PendingActions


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


def _valkey(s: Settings) -> redis.Redis:
    return redis.Redis.from_url(
        s.valkey_url,
        username=s.valkey_username,
        password=s.valkey_gateway_password.get_secret_value(),
        socket_timeout=3,
        socket_connect_timeout=3,
    )


def make_pending_actions(s: Settings) -> PendingActions:
    if s.approval_store == "valkey":
        return ValkeyPendingActions(_valkey(s), _now)
    return InMemoryPendingActions(_now)


def make_idempotency(s: Settings) -> IdempotencyStore:
    """Same backend as the pending actions: a key must outlive a process restart exactly when they do."""
    if s.approval_store == "valkey":
        return ValkeyIdempotencyStore(_valkey(s))
    return InMemoryIdempotencyStore()


def build(
    settings: Settings | None = None,
    verifier: TokenVerifier | None = None,
    pseudonymizer: Pseudonymizer | None = None,
    approval_verifier: TokenVerifier | None = None,
) -> Gateway:
    s = settings or Settings()
    install_for_service()  # no personal data in log lines (messages, args, tracebacks)
    setup_tracing("tools-gateway", telemetry_settings(s))  # MCP 2.x opens the server spans itself
    pseudonymizer = pseudonymizer or make_pseudonymizer(s)
    verifier = verifier or JwksTokenVerifier(
        s.keycloak_issuer, s.keycloak_jwks_url, frozenset(_csv(s.allowed_clients))
    )
    approval_verifier = approval_verifier or JwksTokenVerifier(
        s.keycloak_issuer, s.keycloak_jwks_url, frozenset(_csv(s.approval_clients))
    )
    reorder_log = InMemoryReorderLog()
    approvals = make_pending_actions(s)
    server = build_server(
        build_use_cases(
            load_repositories(s.data_dir),
            approvals,
            timedelta(seconds=s.approval_ttl_seconds),
            make_idempotency(s),
        ),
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
    app = server.streamable_http_app(host=s.host, transport_security=security)
    # the human side of P04: plain HTTP routes, outside MCP (no tool can reach them)
    for route in approval_routes(
        ListPending(approvals), DecideAction(approvals, reorder_log, _now), approval_verifier
    ):
        app.router.routes.append(route)
    return Gateway(app, reorder_log, approvals)


def create_app(settings: Settings | None = None) -> Starlette:
    return build(settings).app
