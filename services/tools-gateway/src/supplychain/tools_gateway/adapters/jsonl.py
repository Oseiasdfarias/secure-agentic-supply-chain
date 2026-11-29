"""Repositories backed by the synthetic JSONL files (local stand-in for DynamoDB tables)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from supplychain.domain.catalog import InventoryItem, Sku, Supplier
from supplychain.domain.identifiers import Cnpj
from supplychain.domain.orders import Order, OrderItem, OrderStatus
from supplychain.domain.quality import Inspection, InspectionResult
from supplychain.tools_gateway.application.ports import (
    InspectionRepository,
    InventoryRepository,
    OrderRepository,
    SupplierRepository,
)


def _rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class JsonlInventoryRepository:
    def __init__(self, path: Path) -> None:
        items = (
            InventoryItem(
                Sku.parse(r["id"]),
                r["name"],
                r["category"],
                r["supplier_id"],
                r["stock"],
                r["reorder_point"],
                Decimal(str(r["unit_cost"])),
            )
            for r in _rows(path)
        )
        self._by_sku = {i.sku.value: i for i in items}

    def get(self, sku: Sku) -> InventoryItem | None:
        return self._by_sku.get(sku.value)

    def all(self) -> Sequence[InventoryItem]:
        return list(self._by_sku.values())


class JsonlSupplierRepository:
    def __init__(self, path: Path) -> None:
        self._by_id = {
            r["id"]: Supplier(r["id"], r["name"], Cnpj.parse(r["cnpj"]), r["city"], r["uf"], r["rating"])
            for r in _rows(path)
        }

    def get(self, supplier_id: str) -> Supplier | None:
        return self._by_id.get(supplier_id)

    def all(self) -> Sequence[Supplier]:
        return list(self._by_id.values())


class JsonlOrderRepository:
    def __init__(self, path: Path) -> None:
        self._by_id = {r["id"]: self._order(r) for r in _rows(path)}

    @staticmethod
    def _order(r: dict[str, Any]) -> Order:
        items = tuple(OrderItem(Sku.parse(i["sku"]), i["qty"]) for i in r["items"])
        return Order(
            r["id"],
            r["customer_id"],
            r["driver_id"],
            items,
            OrderStatus(r["status"]),
            date.fromisoformat(r["created_at"]),
        )

    def get(self, order_id: str) -> Order | None:
        return self._by_id.get(order_id)

    def all(self) -> Sequence[Order]:
        return list(self._by_id.values())


class JsonlInspectionRepository:
    def __init__(self, path: Path) -> None:
        self._rows = [
            Inspection(
                r["id"],
                r["supplier_id"],
                Sku.parse(r["sku"]),
                InspectionResult(r["result"]),
                r["defect_rate"],
                date.fromisoformat(r["date"]),
            )
            for r in _rows(path)
        ]

    def all(self) -> Sequence[Inspection]:
        return list(self._rows)


@dataclass(frozen=True, slots=True)
class Repositories:
    inventory: InventoryRepository
    suppliers: SupplierRepository
    orders: OrderRepository
    inspections: InspectionRepository


def load_repositories(data_dir: Path) -> Repositories:
    """Read every table once at start-up; the data set is small and read-only."""
    return Repositories(
        inventory=JsonlInventoryRepository(data_dir / "inventory.jsonl"),
        suppliers=JsonlSupplierRepository(data_dir / "suppliers.jsonl"),
        orders=JsonlOrderRepository(data_dir / "orders.jsonl"),
        inspections=JsonlInspectionRepository(data_dir / "inspections.jsonl"),
    )
