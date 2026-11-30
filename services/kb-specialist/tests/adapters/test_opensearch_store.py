import json

import httpx
import pytest

from supplychain.kb_specialist.adapters.ollama_embedder import OllamaEmbedder
from supplychain.kb_specialist.adapters.opensearch_store import INDEX_BODY, OpenSearchVectorStore
from supplychain.kb_specialist.application.errors import KnowledgeBaseUnavailableError
from supplychain.kb_specialist.application.model import Chunk


def test_index_mapping_matches_the_lab():
    props = INDEX_BODY["mappings"]["properties"]
    vector = props["bedrock-kb-vector"]
    assert vector["type"] == "knn_vector"
    assert vector["dimension"] == 1024
    assert vector["method"]["engine"] == "faiss"
    assert vector["method"]["space_type"] == "innerproduct"  # dot product on unit vectors
    assert props["AMAZON_BEDROCK_TEXT_CHUNK"]["type"] == "text"
    assert "AMAZON_BEDROCK_METADATA" in props
    assert INDEX_BODY["settings"]["index"]["knn"] is True


def recorder(responses):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        raw = request.content.decode() or "null"
        body = json.loads(raw) if request.headers.get("content-type") != "application/x-ndjson" else raw
        calls.append((request.method, request.url.path, body))
        return responses(request)

    return calls, httpx.Client(transport=httpx.MockTransport(handler), base_url="http://os")


def test_ensure_index_creates_only_when_missing():
    calls, client = recorder(lambda r: httpx.Response(404 if r.method == "HEAD" else 200, json={}))
    OpenSearchVectorStore(client, "bedrock-knowledge-base-index").ensure_index()
    assert [(m, p) for m, p, _ in calls] == [
        ("HEAD", "/bedrock-knowledge-base-index"),
        ("PUT", "/bedrock-knowledge-base-index"),
    ]
    calls, client = recorder(lambda r: httpx.Response(200, json={}))
    OpenSearchVectorStore(client, "bedrock-knowledge-base-index").ensure_index()
    assert [m for m, _, _ in calls] == ["HEAD"]


def test_upsert_uses_bulk_with_stable_ids_and_lab_fields():
    calls, client = recorder(lambda r: httpx.Response(200, json={"errors": False, "items": []}))
    chunk = Chunk("a.md", "T", "H", "texto", 0)
    OpenSearchVectorStore(client, "kb").upsert([chunk], [[0.1, 0.2]])
    method, path, body = calls[0]
    assert (method, path) == ("POST", "/_bulk")
    action, doc = (json.loads(line) for line in body.strip().splitlines())
    assert action == {"index": {"_index": "kb", "_id": chunk.id}}
    assert doc == {
        "bedrock-kb-vector": [0.1, 0.2],
        "AMAZON_BEDROCK_TEXT_CHUNK": "texto",
        "AMAZON_BEDROCK_METADATA": {
            "source": "a.md",
            "title": "T",
            "heading": "H",
            "position": 0,
            "flagged": False,
        },
    }


def test_bulk_errors_are_raised():
    _, client = recorder(
        lambda r: httpx.Response(200, json={"errors": True, "items": [{"index": {"error": {"type": "x"}}}]})
    )
    with pytest.raises(KnowledgeBaseUnavailableError):
        OpenSearchVectorStore(client, "kb").upsert([Chunk("a.md", "T", "H", "t", 0)], [[0.1]])


def test_search_is_a_knn_query_returning_chunks():
    hit = {
        "_source": {
            "AMAZON_BEDROCK_TEXT_CHUNK": "texto",
            "AMAZON_BEDROCK_METADATA": {"source": "a.md", "title": "T", "heading": "H", "position": 2},
        }
    }
    calls, client = recorder(lambda r: httpx.Response(200, json={"hits": {"hits": [hit]}}))
    found = OpenSearchVectorStore(client, "kb").search([0.5, 0.5], 4)
    assert found == [Chunk("a.md", "T", "H", "texto", 2)]
    _, path, body = calls[0]
    assert path == "/kb/_search"
    assert body["query"]["knn"]["bedrock-kb-vector"] == {"vector": [0.5, 0.5], "k": 4}
    assert body["size"] == 4


def test_store_down_is_kb_unavailable():
    def down(request):
        raise httpx.ConnectError("refused")

    client = httpx.Client(transport=httpx.MockTransport(down), base_url="http://os")
    with pytest.raises(KnowledgeBaseUnavailableError):
        OpenSearchVectorStore(client, "kb").search([0.1], 4)


def test_embedder_normalises_and_batches():
    calls, client = recorder(lambda r: httpx.Response(200, json={"embeddings": [[3.0, 4.0], [0.0, 2.0]]}))
    vectors = OllamaEmbedder(client, "bge-m3").embed(["a", "b"])
    assert vectors == [[0.6, 0.8], [0.0, 1.0]]
    assert calls[0][1:] == ("/api/embed", {"model": "bge-m3", "input": ["a", "b"]})


def test_embedder_garbage_is_kb_unavailable():
    _, client = recorder(lambda r: httpx.Response(200, json={"oops": 1}))
    with pytest.raises(KnowledgeBaseUnavailableError):
        OllamaEmbedder(client, "bge-m3").embed(["a"])


def test_replace_all_recreates_the_index():
    calls, client = recorder(lambda r: httpx.Response(200, json={}))
    OpenSearchVectorStore(client, "kb").replace_all()
    assert [(m, p) for m, p, _ in calls][:2] == [("DELETE", "/kb"), ("PUT", "/kb")]


def test_flagged_survives_the_round_trip():
    meta = {"source": "a.md", "title": "T", "heading": "H", "position": 0, "flagged": True}
    hit = {"_source": {"AMAZON_BEDROCK_TEXT_CHUNK": "t", "AMAZON_BEDROCK_METADATA": meta}}
    _, client = recorder(lambda r: httpx.Response(200, json={"hits": {"hits": [hit]}}))
    assert OpenSearchVectorStore(client, "kb").search([0.1], 1)[0].flagged
