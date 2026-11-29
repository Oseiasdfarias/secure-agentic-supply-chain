from datetime import UTC, datetime

import pytest
from gateway_fakes import ITEMS, InMemoryInventoryRepository

from supplychain.tools_gateway.adapters.memory import InMemoryReorderLog
from supplychain.tools_gateway.application.errors import InvalidInputError, NotFoundError
from supplychain.tools_gateway.application.use_cases import RequestReorder

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


def make() -> tuple[RequestReorder, InMemoryReorderLog]:
    log = InMemoryReorderLog()
    return RequestReorder(InMemoryInventoryRepository(ITEMS), log, clock=lambda: NOW), log


def test_records_request_with_the_caller():
    use_case, log = make()
    view = use_case("sku-0001", 50, requested_by="supervisor-client")
    assert view.to_dict() == {
        "sku": "SKU-0001",
        "qty": 50,
        "requested_by": "supervisor-client",
        "created_at": "2026-11-29T12:00:00+00:00",
    }
    assert len(log.all()) == 1


@pytest.mark.parametrize("qty", [0, -3, 10_001])
def test_quantity_bounds(qty):
    use_case, log = make()
    with pytest.raises(InvalidInputError, match="quantity"):
        use_case("SKU-0001", qty, requested_by="supervisor-client")
    assert log.all() == []


def test_unknown_sku():
    use_case, log = make()
    with pytest.raises(NotFoundError):
        use_case("SKU-9999", 5, requested_by="supervisor-client")
    assert log.all() == []
