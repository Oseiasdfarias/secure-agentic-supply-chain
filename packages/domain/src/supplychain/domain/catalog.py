"""Catalog: suppliers and the inventory they supply."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar

from supplychain.domain.errors import InvalidEntityError
from supplychain.domain.identifiers import Cnpj, Identifier

MIN_RATING, MAX_RATING = 1, 5


@dataclass(frozen=True, slots=True, repr=False)
class Sku(Identifier):
    """Stock-keeping unit code, ``SKU-0000``."""

    KIND: ClassVar[str] = "SKU"
    _FORMAT: ClassVar[re.Pattern[str]] = re.compile(r"SKU-[0-9]{4}")

    @classmethod
    def _normalise(cls, s: str) -> str | None:
        upper = s.upper()
        return upper if cls._FORMAT.fullmatch(upper) else None

    @classmethod
    def _valid_normalised(cls, value: str) -> bool:
        return bool(cls._FORMAT.fullmatch(value))

    def __repr__(self) -> str:
        return f"Sku({self.value})"  # not personal data: safe to show


@dataclass(frozen=True, slots=True)
class Supplier:
    id: str
    name: str
    cnpj: Cnpj
    city: str
    uf: str
    rating: int

    def __post_init__(self) -> None:
        if not MIN_RATING <= self.rating <= MAX_RATING:
            raise InvalidEntityError("supplier", f"rating must be between {MIN_RATING} and {MAX_RATING}")


@dataclass(frozen=True, slots=True)
class InventoryItem:
    sku: Sku
    name: str
    category: str
    supplier_id: str
    stock: int
    reorder_point: int
    unit_cost: Decimal

    def __post_init__(self) -> None:
        if self.stock < 0 or self.reorder_point < 0:
            raise InvalidEntityError("inventory item", "stock and reorder point must not be negative")

    @property
    def needs_reorder(self) -> bool:
        return self.stock <= self.reorder_point
