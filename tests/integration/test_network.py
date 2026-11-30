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
        ],
    )
    assert set(result.values()) == {403}, result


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
