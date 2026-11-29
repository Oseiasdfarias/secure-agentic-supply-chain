"""The same assertions run against the in-memory fakes and the JSONL adapter, so fakes can't drift."""

from pathlib import Path

import pytest
from gateway_fakes import (
    InMemoryInspectionRepository,
    InMemoryInventoryRepository,
    InMemoryOrderRepository,
    InMemorySupplierRepository,
)

from supplychain.datagen.tables import COUNTS
from supplychain.domain.catalog import Sku
from supplychain.tools_gateway.adapters.jsonl import Repositories, load_repositories

DATA = Path(__file__).resolve().parents[4] / "data" / "generated"


def jsonl() -> Repositories:
    return load_repositories(DATA)


def fakes() -> Repositories:
    real = load_repositories(DATA)
    return Repositories(
        inventory=InMemoryInventoryRepository(real.inventory.all()),
        suppliers=InMemorySupplierRepository(real.suppliers.all()),
        orders=InMemoryOrderRepository(real.orders.all()),
        inspections=InMemoryInspectionRepository(real.inspections.all()),
        customers=real.customers,
        drivers=real.drivers,
    )


@pytest.fixture(params=[jsonl, fakes], ids=["jsonl", "in-memory"])
def repos(request: pytest.FixtureRequest) -> Repositories:
    return request.param()


def test_counts(repos):
    assert len(repos.inventory.all()) == COUNTS["inventory"]
    assert len(repos.suppliers.all()) == COUNTS["suppliers"]
    assert len(repos.orders.all()) == COUNTS["orders"]
    assert len(repos.inspections.all()) == COUNTS["inspections"]


def test_get_existing_and_missing(repos):
    assert repos.inventory.get(Sku.parse("SKU-0001")) is not None
    assert repos.inventory.get(Sku.parse("SKU-9999")) is None
    assert repos.suppliers.get("S001") is not None
    assert repos.suppliers.get("S999") is None
    assert repos.orders.get("O0001") is not None
    assert repos.orders.get("O9999") is None
