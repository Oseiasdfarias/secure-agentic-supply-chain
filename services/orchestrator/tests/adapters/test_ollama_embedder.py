import httpx
import pytest

from supplychain.orchestrator.adapters.ollama_embedder import OllamaEmbedder


def client(handler) -> httpx.Client:
    return httpx.Client(base_url="http://ollama", transport=httpx.MockTransport(handler))


def test_embeds_through_api_embed_and_normalises():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"], seen["body"] = request.url.path, request.read()
        return httpx.Response(200, json={"embeddings": [[3.0, 4.0], [0.0, 0.0]]})

    vectors = OllamaEmbedder(client(handler), "bge-m3").embed(["a", "b"])
    assert seen["path"] == "/api/embed"
    assert b'"model":"bge-m3"' in seen["body"].replace(b" ", b"")
    assert vectors == [pytest.approx([0.6, 0.8]), [0.0, 0.0]]


def test_errors_propagate_for_the_store_to_degrade():
    with pytest.raises(httpx.HTTPStatusError):
        OllamaEmbedder(client(lambda _: httpx.Response(500)), "bge-m3").embed(["a"])
