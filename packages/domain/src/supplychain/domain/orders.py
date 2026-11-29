"""Customer orders."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from supplychain.domain.catalog import Sku
from supplychain.domain.errors import InvalidEntityError


class OrderStatus(StrEnum):
    PLACED = "placed"
    PICKED = "picked"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    RETURNED = "returned"


@dataclass(frozen=True, slots=True)
class OrderItem:
    sku: Sku
    qty: int

    def __post_init__(self) -> None:
        if self.qty < 1:
            raise InvalidEntityError("order item", "quantity must be at least 1")


@dataclass(frozen=True, slots=True)
class Order:
    id: str
    customer_id: str
    driver_id: str
    items: tuple[OrderItem, ...]
    status: OrderStatus
    created_at: date

    def __post_init__(self) -> None:
        if not self.items:
            raise InvalidEntityError("order", "an order needs at least one item")

    @property
    def total_units(self) -> int:
        return sum(item.qty for item in self.items)
