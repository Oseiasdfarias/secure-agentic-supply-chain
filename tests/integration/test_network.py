"""Lab challenge F, live: probes run inside the containers of `make up` (docker compose exec)."""

import json
import os
import subprocess

import httpx
import pytest
from integration_support import ROOT, token

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1 (needs make up)"
    ),
]
PROBE = """
import json, sys, urllib.request as u
def go(url, proxy):
    handler = u.ProxyHandler({"http": proxy, "https": proxy} if proxy else {})
    try:
        return u.build_opener(handler).open(url, timeout=6).status
    except Exception as e:
        return getattr(e, "code", None) or type(e).__name__
print(json.dumps({url: go(url, proxy or None) for url, proxy in json.loads(sys.argv[1])}))
"""
PROXY = "http://egress-proxy:8888"


def probe(service: str, targets: list[tuple[str, str]]) -> dict[str, object]:
    out = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            service,
            "/app/.venv/bin/python",
            "-c",
            PROBE,
            json.dumps(targets),
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return json.loads(out.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("service", ["orchestrator", "kb-specialist", "tools-gateway"])
def test_containers_cannot_reach_the_internet_directly(service):
    result = probe(service, [("http://example.com", ""), ("https://api.openai.com/v1/models", "")])
    assert all(isinstance(v, str) for v in result.values()), result  # network errors, never an HTTP status


def test_proxy_denies_unlisted_destinations():
    result = probe(
        "orchestrator",
        [
            ("http://example.com", PROXY),
            ("http://api.openai.com.evil.com", PROXY),
            ("http://1.1.1.1", PROXY),
            ("http://host.docker.internal:4566/", PROXY),  # another port of the host (another project)
            ("http://host.docker.internal:8025/", PROXY),
            ("http://host.docker.internal:11434/api/tags", PROXY),  # Ollama itself, not the endpoint
            ("http://api.openai.com/v1/models", PROXY),  # plain HTTP would carry the key in clear
            ("http://api.openai.com:8080/", PROXY),
            ("http://host.docker.internal:11435@example.com/", PROXY),
        ],
    )
    assert set(result.values()) == {403}, result


SOCKETS = """
import json, socket
out = {}
for host, port in (("172.31.250.1", 11435), ("172.17.0.1", 11435), ("172.31.251.1", 1716)):
    try:
        socket.create_connection((host, port), timeout=4).close()
        out[f"{host}:{port}"] = "open"
    except OSError as e:
        out[f"{host}:{port}"] = type(e).__name__
for name in ("example.com", "exfil-abc123.example.com", "keycloak"):
    try:
        socket.gethostbyname(name)
        out[name] = "resolved"
    except OSError as e:
        out[name] = type(e).__name__
print(json.dumps(out))
"""


def sockets(service: str) -> dict[str, str]:
    out = subprocess.run(
        ["docker", "compose", "exec", "-T", service, "/app/.venv/bin/python", "-c", SOCKETS],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return json.loads(out.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("service", ["orchestrator", "kb-specialist", "tools-gateway"])
def test_no_external_dns(service):
    result = sockets(service)
    assert result["keycloak"] == "resolved", result  # internal names still resolve
    assert result["example.com"] != "resolved", result  # DNS would be an exfiltration channel
    assert result["exfil-abc123.example.com"] != "resolved", result


@pytest.mark.parametrize("service", ["orchestrator", "kb-specialist", "tools-gateway"])
def test_the_model_relay_answers_only_the_proxy(service):
    """socat's range= closes connections from outside the egress subnet before forwarding a byte."""
    probe_relay = (
        "import socket; s = socket.create_connection(('172.31.250.1', 11435), timeout=4); "
        "s.sendall(b'GET /api/tags HTTP/1.0\\r\\n\\r\\n'); print(repr(s.recv(64)))"
    )
    out = subprocess.run(
        ["docker", "compose", "exec", "-T", service, "/app/.venv/bin/python", "-c", probe_relay],
        check=False,  # a refused connection is the expected outcome
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert "HTTP/1" not in out.stdout, out.stdout


def test_proxy_allows_the_model_endpoint_and_openai():
    result = probe(
        "orchestrator",
        [
            ("http://host.docker.internal:11435/api/tags", PROXY),
            ("https://api.openai.com/v1/models", PROXY),
        ],
    )
    assert result["http://host.docker.internal:11435/api/tags"] == 200
    assert result["https://api.openai.com/v1/models"] == 401  # reached OpenAI; no key sent


def test_containerized_orchestrator_answers():
    headers = {"Authorization": f"Bearer {token('analyst')}"}
    for _ in range(2):  # 3B model: allow one retry
        body = httpx.post(
            "http://127.0.0.1:8080/invocations",
            json={"prompt": "How many units of SKU-0013 are in stock?"},
            headers=headers,
            timeout=600,
        ).json()
        if "8" in body.get("result", ""):
            return
    pytest.fail(f"stock answer did not contain 8: {body}")


@pytest.mark.parametrize("service", ["orchestrator", "tools-gateway"])
def test_host_services_are_not_reachable(service):
    """Needs the host rule (ADR 0010), which is not persistent across reboots."""
    result = sockets(service)
    assert result["172.31.251.1:1716"] != "open", f"run `make host-firewall` on this host: {result}"
