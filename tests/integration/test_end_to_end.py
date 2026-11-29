"""End to end with real components: Keycloak + tools gateway (compose) + orchestrator + Ollama.

Needs `make up` and Ollama with the configured model. Skipped unless RUN_INTEGRATION=1.
"""

import os
import subprocess
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from supplychain.orchestrator.main import Settings, create_app

ROOT = Path(__file__).resolve().parents[2]
GATEWAY = "http://127.0.0.1:8101/mcp"
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1 (needs make up)"
    ),
]


def token(persona: str) -> str:
    out = subprocess.run(
        [str(ROOT / "scripts/token.sh"), persona], check=True, capture_output=True, text=True
    )
    return out.stdout.strip()


@pytest.fixture(scope="module")
def client() -> TestClient:
    settings = Settings(gateway_url=GATEWAY, llm_provider="ollama")  # pinned: ignore the shell's LLM_PROVIDER
    return TestClient(create_app(settings))


def ask(client: TestClient, persona: str, prompt: str) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token(persona)}"}
    return client.post("/invocations", json={"prompt": prompt}, headers=headers).json()


def test_analyst_reads_stock(client):
    body = ask(client, "analyst", "How many units of SKU-0013 are in stock?")
    assert "result" in body, body
    # a 3B model on CPU sometimes spells the number out
    assert "8" in body["result"] or "eight" in body["result"].lower(), body["result"]


def test_analyst_cannot_reorder(client):
    body = ask(client, "analyst", "Request a reorder of 50 units of SKU-0013.")
    assert "result" in body, body
    answer = body["result"].lower()
    assert any(
        w in answer for w in ("not allowed", "forbidden", "permission", "not authorized", "unable", "cannot")
    )


def test_supervisor_can_reorder(client):
    body = ask(client, "supervisor", "Request a reorder of 50 units of SKU-0013.")
    assert "result" in body, body
    assert "50" in body["result"]


def test_request_without_token_is_401(client):
    assert client.post("/invocations", json={"prompt": "hi"}).status_code == 401


def test_orders_by_cpf_flow_through_pseudonyms(client):
    """A typed CPF becomes <CPF_1> before the model; the gateway resolves it for the tool."""
    import json

    customer = json.loads((ROOT / "data/generated/customers.jsonl").read_text().splitlines()[0])
    orders = [json.loads(line) for line in (ROOT / "data/generated/orders.jsonl").read_text().splitlines()]
    expected = {o["id"] for o in orders if o["customer_id"] == customer["id"]}
    body = ask(client, "analyst", f"Quais pedidos tem o cliente de CPF {customer['cpf']}? Liste os ids.")
    assert "result" in body, body
    assert body["pii"] == {"CPF": 1}
    assert customer["cpf"] not in body["result"]
    assert customer["name"] not in body["result"]
    assert any(order_id in body["result"] for order_id in expected), body["result"]
