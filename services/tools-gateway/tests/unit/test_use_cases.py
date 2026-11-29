import dataclasses

import pytest
from gateway_fakes import (
    INSPECTIONS,
    ITEMS,
    ORDERS,
    SUPPLIERS,
    InMemoryInspectionRepository,
    InMemoryInventoryRepository,
    InMemoryOrderRepository,
    InMemorySupplierRepository,
)

from supplychain.tools_gateway.application import dto
from supplychain.tools_gateway.application.errors import InvalidInputError, NotFoundError
from supplychain.tools_gateway.application.use_cases import (
    GetInspections,
    GetItem,
    GetOrderStatus,
    GetSupplier,
    ListLowStock,
    ListOrdersByStatus,
    ListSuppliers,
    SupplierQualitySummary,
)

inventory = InMemoryInventoryRepository(ITEMS)
suppliers = InMemorySupplierRepository(SUPPLIERS)
orders = InMemoryOrderRepository(ORDERS)
inspections = InMemoryInspectionRepository(INSPECTIONS)


def test_get_item():
    view = GetItem(inventory)("sku-0001")
    assert view.sku == "SKU-0001"
    assert view.stock == 5
    assert view.needs_reorder is True


def test_list_low_stock_sorted_by_shortfall():
    views = ListLowStock(inventory)()
    assert [v.sku for v in views] == ["SKU-0001", "SKU-0003"]


def test_suppliers():
    assert GetSupplier(suppliers)("S001").name == "ACME Embalagens"
    assert [s.id for s in ListSuppliers(suppliers)(min_rating=3)] == ["S001"]


def test_orders():
    view = GetOrderStatus(orders)("O0002")
    assert view.status == "placed"
    assert view.total_units == 5
    assert view.items == (("SKU-0002", 1), ("SKU-0003", 4))
    assert [o.id for o in ListOrdersByStatus(orders)("shipped")] == ["O0001"]


def test_inspections_and_quality_summary():
    assert [i.id for i in GetInspections(inspections)(supplier_id="S002")] == ["Q001", "Q002"]
    assert [i.id for i in GetInspections(inspections)(sku="SKU-0002")] == ["Q003"]
    summary = SupplierQualitySummary(suppliers, inspections)("S002")
    assert summary.inspections == 2
    assert summary.pass_rate == 0.5
    assert summary.avg_defect_rate == pytest.approx(0.045)
    assert summary.failed_skus == ("SKU-0001",)


@pytest.mark.parametrize(
    "call",
    [
        lambda: GetItem(inventory)("'; DROP"),
        lambda: GetItem(inventory)(""),
        lambda: GetSupplier(suppliers)("supplier-1"),
        lambda: GetOrderStatus(orders)("1"),
        lambda: ListOrdersByStatus(orders)("lost"),
        lambda: GetInspections(inspections)(supplier_id="x"),
    ],
)
def test_input_validation(call):
    with pytest.raises(InvalidInputError):
        call()


def test_limits_are_clamped():
    assert len(ListLowStock(inventory)(limit=-5)) == 1
    assert len(ListLowStock(inventory)(limit=10_000)) == 2


@pytest.mark.parametrize(
    "call",
    [
        lambda: GetItem(inventory)("SKU-9999"),
        lambda: GetSupplier(suppliers)("S999"),
        lambda: GetOrderStatus(orders)("O9999"),
        lambda: SupplierQualitySummary(suppliers, inspections)("S999"),
    ],
)
def test_not_found(call):
    with pytest.raises(NotFoundError, match="not found"):
        call()


PERSONAL_FIELDS = {
    "cpf",
    "cnh",
    "plate",
    "email",
    "phone",
    "contact_name",
    "address",
    "delivery_address",
    "notes",
    "inspector",
    "cnpj",
}


def test_views_have_no_personal_fields():
    views = [dto.ItemView, dto.SupplierView, dto.OrderView, dto.InspectionView, dto.QualitySummary]
    for view in views:
        assert {f.name for f in dataclasses.fields(view)} & PERSONAL_FIELDS == set(), view.__name__


def test_views_serialise_to_json_safe_dicts():
    import json

    json.dumps(GetOrderStatus(orders)("O0001").to_dict())
    json.dumps(SupplierQualitySummary(suppliers, inspections)("S002").to_dict())


def test_gateway_settings_read_dotenv():
    from supplychain.tools_gateway.main import Settings

    assert Settings.model_config.get("env_file") == ".env"
