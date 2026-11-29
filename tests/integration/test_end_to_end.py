"""End to end with a real local model: tools gateway (MCP) + orchestrator + Ollama.

Skipped unless RUN_INTEGRATION=1 (needs Ollama with the configured model running).
"""

import json
import os
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from starlette.testclient import TestClient

from supplychain.orchestrator.main import Settings as OrchestratorSettings
from supplychain.orchestrator.main import create_app as create_orchestrator
from supplychain.tools_gateway.main import Settings as GatewaySettings
from supplychain.tools_gateway.main import create_app as create_gateway

ROOT = Path(__file__).resolve().parents[2]
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1 (needs Ollama)"
    ),
]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def gateway_url():
    port = free_port()
    settings = GatewaySettings(data_dir=ROOT / "data" / "generated", host="127.0.0.1", port=port)
    server = uvicorn.Server(
        uvicorn.Config(create_gateway(settings), host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/mcp"
    server.should_exit = True
    thread.join(timeout=5)


def test_answers_stock_question_with_the_tool(gateway_url):
    item = json.loads((ROOT / "data/generated/inventory.jsonl").read_text().splitlines()[0])
    app = create_orchestrator(OrchestratorSettings(gateway_url=gateway_url))
    body = (
        TestClient(app)
        .post("/invocations", json={"prompt": "How many units of SKU-0001 are in stock?"})
        .json()
    )
    assert "result" in body, body
    assert str(item["stock"]) in body["result"]
