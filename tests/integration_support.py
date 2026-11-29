"""Helpers shared by the integration tests: Keycloak tokens and calls to the orchestrator's AgentCore API."""

import subprocess
from pathlib import Path

from starlette.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
GATEWAY = "http://127.0.0.1:8101/mcp"
SESSION_HEADER = "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id"


def token(persona: str) -> str:
    out = subprocess.run(
        [str(ROOT / "scripts/token.sh"), persona], check=True, capture_output=True, text=True
    )
    return out.stdout.strip()


def ask(client: TestClient, persona: str, prompt: str, session: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token(persona)}"}
    if session is not None:
        headers[SESSION_HEADER] = session
    return client.post("/invocations", json={"prompt": prompt}, headers=headers).json()
