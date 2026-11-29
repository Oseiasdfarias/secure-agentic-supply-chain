"""Composition root: configuration → repositories → use cases → MCP server → ASGI app."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.applications import Starlette

from supplychain.tools_gateway.adapters.jsonl import Repositories, load_repositories
from supplychain.tools_gateway.adapters.mcp_server import build_server
from supplychain.tools_gateway.application.use_cases import (
    GetInspections,
    GetItem,
    GetOrderStatus,
    GetSupplier,
    ListLowStock,
    ListOrdersByStatus,
    ListSuppliers,
    SupplierQualitySummary,
    UseCases,
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore", env_file=".env")

    data_dir: Path = Path("data/generated")
    host: str = "127.0.0.1"
    port: int = 8001


def build_use_cases(repos: Repositories) -> UseCases:
    return UseCases(
        get_item=GetItem(repos.inventory),
        list_low_stock=ListLowStock(repos.inventory),
        get_supplier=GetSupplier(repos.suppliers),
        list_suppliers=ListSuppliers(repos.suppliers),
        get_order_status=GetOrderStatus(repos.orders),
        list_orders_by_status=ListOrdersByStatus(repos.orders),
        get_inspections=GetInspections(repos.inspections),
        supplier_quality_summary=SupplierQualitySummary(repos.suppliers, repos.inspections),
    )


def create_app(settings: Settings | None = None) -> Starlette:
    settings = settings or Settings()
    server = build_server(build_use_cases(load_repositories(settings.data_dir)))
    return server.streamable_http_app(host=settings.host)
