from datetime import date
from decimal import Decimal

import pytest

from supplychain.domain.catalog import InventoryItem, Sku, Supplier
from supplychain.domain.errors import InvalidEntityError, InvalidIdentifierError
from supplychain.domain.identifiers import Cnpj
from supplychain.domain.orders import Order, OrderItem, OrderStatus
from supplychain.domain.quality import Inspection, InspectionResult

CNPJ = Cnpj.parse("11.222.333/0001-81")


def item(stock: int = 10, reorder: int = 20) -> InventoryItem:
    return InventoryItem(
        Sku.parse("SKU-0001"), "Rolamento M", "peças", "S001", stock, reorder, Decimal("9.90")
    )


def test_sku():
    assert Sku.parse(" sku-0001 ".upper()).value == "SKU-0001"
    assert not Sku.is_valid("SKU-1")
    with pytest.raises(InvalidIdentifierError):
        Sku.parse("'; DROP")


def test_supplier_rating_bounds():
    assert Supplier("S001", "ACME", CNPJ, "Porto Alegre", "RS", 5).rating == 5
    for bad in (0, 6):
        with pytest.raises(InvalidEntityError, match="invalid supplier"):
            Supplier("S001", "ACME", CNPJ, "Porto Alegre", "RS", bad)


def test_inventory_item():
    assert item(10, 20).needs_reorder
    assert not item(30, 20).needs_reorder
    assert item(20, 20).needs_reorder
    with pytest.raises(InvalidEntityError):
        item(-1, 20)


def test_order():
    o = Order(
        "O0001",
        "C001",
        "D001",
        (OrderItem(Sku.parse("SKU-0001"), 2), OrderItem(Sku.parse("SKU-0002"), 3)),
        OrderStatus("shipped"),
        date(2026, 3, 1),
    )
    assert o.total_units == 5
    assert o.status is OrderStatus.SHIPPED
    with pytest.raises(InvalidEntityError):
        OrderItem(Sku.parse("SKU-0001"), 0)
    with pytest.raises(InvalidEntityError):
        Order("O0002", "C001", "D001", (), OrderStatus.PLACED, date(2026, 3, 1))
    with pytest.raises(ValueError, match="lost"):
        OrderStatus("lost")


def test_inspection_defect_rate_bounds():
    ok = Inspection("Q001", "S001", Sku.parse("SKU-0001"), InspectionResult("pass"), 0.01, date(2026, 2, 1))
    assert ok.result is InspectionResult.PASS
    with pytest.raises(InvalidEntityError):
        Inspection("Q002", "S001", Sku.parse("SKU-0001"), InspectionResult.FAIL, 1.5, date(2026, 2, 1))


def test_entity_errors_do_not_echo_values():
    with pytest.raises(InvalidEntityError) as exc:
        Supplier("S001", "ACME", CNPJ, "Porto Alegre", "RS", 99)
    assert "99" not in str(exc.value)
