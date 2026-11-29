"""PII boundary over real MCP/HTTP: arguments resolved, results pseudonymized, errors sanitized."""

import json

import pytest
from gateway_server import DATA, FakeTokenVerifier, call, running

from supplychain.security.pii.errors import SecurityLayerUnavailableError
from supplychain.security.pii.model import PiiType
from supplychain.security.pii.policy import DataPolicy
from supplychain.security.pii.presidio_detector import PresidioDetector
from supplychain.security.pii.service import Pseudonymizer
from supplychain.security.pii.vaults import InMemoryVault
from supplychain.tools_gateway.main import Settings, build

SETTINGS = Settings(data_dir=DATA)
ANALYST = "analyst-client"


def rows(name: str) -> list[dict]:
    return [json.loads(line) for line in (DATA / f"{name}.jsonl").read_text().splitlines()]


CUSTOMERS = {c["id"]: c for c in rows("customers")}
DRIVERS = {d["id"]: d for d in rows("drivers")}
ORDERS = {o["id"]: o for o in rows("orders")}


class DownVault:
    def tokenize(self, actor, kind, value):
        raise SecurityLayerUnavailableError

    def resolve(self, actor, token):
        raise SecurityLayerUnavailableError


@pytest.fixture(scope="module")
def vault():
    return InMemoryVault()


@pytest.fixture(scope="module")
def gateway(vault):
    pseudonymizer = Pseudonymizer(PresidioDetector(), vault, DataPolicy())
    with running(build(SETTINGS, verifier=FakeTokenVerifier(), pseudonymizer=pseudonymizer).app) as url:
        yield url


def personal_values() -> set[str]:
    values = set()
    for p in list(CUSTOMERS.values()) + list(DRIVERS.values()):
        values |= {p[k] for k in ("name", "cpf", "email", "phone", "address", "cnh", "plate") if k in p}
    return values


@pytest.mark.anyio
async def test_delivery_details_come_back_pseudonymized(gateway):
    order = ORDERS["O0042"]
    text = await call(gateway, "analyst-token", "orders___get_delivery_details", {"order_id": "O0042"})
    customer, driver = CUSTOMERS[order["customer_id"]], DRIVERS[order["driver_id"]]
    for raw in (customer["name"], customer["phone"], customer["address"], driver["name"], driver["plate"]):
        assert raw not in text
    assert "<PERSON_" in text
    assert "<PHONE_" in text


@pytest.mark.anyio
async def test_pseudonym_argument_is_resolved_for_the_lookup(gateway, vault):
    c001 = CUSTOMERS["C001"]
    token = vault.tokenize(ANALYST, PiiType.CPF, c001["cpf"])  # what the orchestrator did with the prompt
    text = await call(gateway, "analyst-token", "customers___find_orders_by_cpf", {"cpf": token})
    payload = json.loads(text)
    assert payload["orders"], payload
    assert c001["cpf"] not in text
    assert c001["name"] not in text


@pytest.mark.anyio
async def test_unknown_or_foreign_tokens_are_not_resolved(gateway, vault):
    vault.tokenize("supervisor-client", PiiType.CPF, CUSTOMERS["C002"]["cpf"])
    text = await call(gateway, "analyst-token", "customers___find_orders_by_cpf", {"cpf": "<CPF_77>"})
    assert "error" in json.loads(text)
    assert CUSTOMERS["C002"]["cpf"] not in text


@pytest.mark.anyio
async def test_argument_validation_errors_do_not_echo_values(gateway):
    text = await call(gateway, "analyst-token", "inventory___list_low_stock", {"limit": "CPF 123.456.789-09"})
    assert "123.456" not in text
    assert "invalid arguments for inventory___list_low_stock" in text


@pytest.mark.anyio
async def test_no_tool_returns_raw_personal_data(gateway):
    calls = {
        "inventory___get_item": {"sku": "SKU-0001"},
        "inventory___list_low_stock": {"limit": 50},
        "suppliers___get_supplier": {"supplier_id": "S001"},
        "suppliers___list_suppliers": {"min_rating": 1},
        "orders___get_order_status": {"order_id": "O0001"},
        "orders___list_orders_by_status": {"status": "shipped", "limit": 50},
        "orders___get_delivery_details": {"order_id": "O0001"},
        "customers___find_orders_by_cpf": {"cpf": CUSTOMERS["C003"]["cpf"]},
        "quality___get_inspections": {"limit": 50},
        "quality___supplier_quality_summary": {"supplier_id": "S001"},
    }
    secrets = personal_values()
    for tool, args in calls.items():
        text = await call(gateway, "analyst-token", tool, args)
        assert [v for v in secrets if v in text] == [], tool


@pytest.mark.anyio
async def test_gateway_vault_down_fails_closed():
    pseudonymizer = Pseudonymizer(PresidioDetector(), DownVault(), DataPolicy())
    with running(build(SETTINGS, verifier=FakeTokenVerifier(), pseudonymizer=pseudonymizer).app) as url:
        text = await call(url, "analyst-token", "orders___get_delivery_details", {"order_id": "O0042"})
    assert json.loads(text) == {"error": "security layer unavailable"}
