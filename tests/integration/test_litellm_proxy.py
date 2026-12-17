"""P11 through the real LiteLLM proxy (the pinned binary from `uv tool install`), between fake upstreams:
local-small fails and local-large answers; the proxy refuses an external model a confidential conversation;
every call leaves a usage line with the persona."""

import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

ROOT = Path(__file__).resolve().parents[2]
KEY = "sk-test-master"

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_INTEGRATION") != "1" or shutil.which("litellm") is None,
        reason="needs RUN_INTEGRATION=1 and the litellm proxy (uv tool install 'litellm[proxy]==1.109.1')",
    ),
]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def upstream(name: str, status: int = 200) -> Starlette:
    """An OpenAI-compatible chat endpoint that answers with its own name, or fails with ``status``."""

    async def chat(request: Request) -> JSONResponse:
        if status != 200:
            return JSONResponse({"error": {"message": "down"}}, status_code=status)
        body = await request.json()
        return JSONResponse(
            {
                "id": "x",
                "object": "chat.completion",
                "created": 0,
                "model": body["model"],
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": f"from {name}"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
        )

    return Starlette(routes=[Route("/v1/chat/completions", chat, methods=["POST"])])


def serve(app: Starlette) -> tuple[uvicorn.Server, str]:
    import threading

    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    return server, f"http://127.0.0.1:{port}/v1"


@pytest.fixture(scope="module")
def proxy(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("litellm")
    servers = [serve(upstream("small", status=503)), serve(upstream("large")), serve(upstream("external"))]
    (small, large, external) = (url for _, url in servers)
    for name in ("callbacks.py", "barrier.py"):
        shutil.copy(ROOT / "config" / "litellm" / name, tmp / name)
    models = [("local-small", small), ("local-large", large), ("external", external)]
    model_list = "\n".join(
        f"  - model_name: {alias}\n    litellm_params:\n      model: openai/fake-{alias}\n"
        f"      api_base: {url}\n      api_key: x"
        for alias, url in models
    )
    (tmp / "config.yaml").write_text(
        f"model_list:\n{model_list}\nrouter_settings:\n  fallbacks:\n    - local-small: [local-large]\n"
        "  num_retries: 0\nlitellm_settings:\n  callbacks: callbacks.handler\n"
        f"general_settings:\n  master_key: {KEY}\n"
    )
    usage = tmp / "usage.jsonl"
    port = free_port()
    env = {
        **os.environ,
        "POLICY_PATH": str(ROOT / "policy" / "data-classification.yaml"),
        "LITELLM_USAGE_LOG": str(usage),
    }
    proc = subprocess.Popen(
        ["litellm", "--config", str(tmp / "config.yaml"), "--port", str(port), "--host", "127.0.0.1"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{url}/health/liveliness", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.5)
    else:
        proc.kill()
        pytest.fail("the litellm proxy did not start")
    yield url, usage
    proc.terminate()
    proc.wait(10)
    for server, _ in servers:
        server.should_exit = True


def chat(url: str, model: str, text: str, user: str = "analyst-client") -> httpx.Response:
    return httpx.post(
        f"{url}/v1/chat/completions",
        headers={"Authorization": f"Bearer {KEY}"},
        json={"model": model, "user": user, "messages": [{"role": "user", "content": text}]},
        timeout=30,
    )


def test_a_failing_local_small_falls_back_to_local_large(proxy):
    url, usage = proxy
    response = chat(url, "local-small", "stock of SKU-0013?", user="fallback-probe")
    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "from large"
    deadline = time.monotonic() + 10
    lines: list[dict] = []
    while time.monotonic() < deadline and not any(line["user"] == "fallback-probe" for line in lines):
        lines = [json.loads(line) for line in usage.read_text().splitlines()] if usage.exists() else []
        time.sleep(0.3)
    assert [line["alias"] for line in lines if line["user"] == "fallback-probe"] == ["local-large"]


def test_the_proxy_refuses_an_external_model_a_confidential_conversation(proxy):
    url, _ = proxy
    response = chat(url, "external", "orders of the customer <CPF_1>?")
    assert response.status_code == 403
    assert "CPF" in response.text


def test_an_external_model_may_take_a_conversation_without_personal_data(proxy):
    url, _ = proxy
    response = chat(url, "external", "stock of SKU-0013?", user="supervisor-client")
    assert response.json()["choices"][0]["message"]["content"] == "from external"


def test_each_call_leaves_a_usage_line_with_the_persona(proxy):
    url, usage = proxy
    chat(url, "external", "hello", user="supervisor-client")
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        lines = [json.loads(line) for line in usage.read_text().splitlines()] if usage.exists() else []
        if any(line["user"] == "supervisor-client" for line in lines):
            break
        time.sleep(0.3)
    assert any(line["user"] == "supervisor-client" and line["prompt_tokens"] == 10 for line in lines)
