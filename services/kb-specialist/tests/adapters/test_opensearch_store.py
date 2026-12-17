import json

import httpx
import pytest

from supplychain.kb_specialist.adapters.ollama_embedder import OllamaEmbedder
from supplychain.kb_specialist.adapters.opensearch_store import INDEX_BODY, OpenSearchVectorStore
from supplychain.kb_specialist.application.errors import (
    KeywordIndexMissingError,
    KnowledgeBaseUnavailableError,
)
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
        "kb_search_text": "T\nH\ntexto",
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


def test_the_keyword_field_holds_what_the_embedding_saw_with_portuguese_analysis():
    assert INDEX_BODY["mappings"]["properties"]["kb_search_text"] == {"type": "text", "analyzer": "brazilian"}
    calls, client = recorder(lambda r: httpx.Response(200, json={"errors": False}))
    chunk = Chunk("p.md", "Política", "Vigência", "Doze meses.", 1)
    OpenSearchVectorStore(client, "idx").upsert([chunk], [[0.1]])
    document = json.loads(calls[0][2].splitlines()[1])
    assert document["kb_search_text"] == "Política\nVigência\nDoze meses."
    assert document["AMAZON_BEDROCK_TEXT_CHUNK"] == "Doze meses."


def test_keyword_search_is_bm25_on_the_searchable_field():
    hit = {
        "_source": {
            "AMAZON_BEDROCK_TEXT_CHUNK": "formato DISC-XXX-0000",
            "AMAZON_BEDROCK_METADATA": {"source": "p.md", "title": "P", "heading": "Cupons", "position": 2},
        }
    }
    calls, client = recorder(
        lambda r: httpx.Response(200, json=MAPPED if r.method == "GET" else {"hits": {"hits": [hit]}})
    )
    store = OpenSearchVectorStore(client, "idx")
    [found] = store.keyword_search("cupom DISC", 20)
    assert calls[0][:2] == ("GET", "/idx/_mapping/field/kb_search_text")
    method, path, body = calls[1]
    assert (method, path) == ("POST", "/idx/_search")
    assert body["size"] == 20
    assert body["query"] == {"match": {"kb_search_text": {"query": "cupom DISC"}}}
    assert (found.source, found.heading, found.text) == ("p.md", "Cupons", "formato DISC-XXX-0000")


MAPPED = {"idx": {"mappings": {"kb_search_text": {"full_name": "kb_search_text", "mapping": {}}}}}


def test_the_field_is_checked_once_then_trusted():
    calls, client = recorder(
        lambda r: httpx.Response(200, json=MAPPED if r.method == "GET" else {"hits": {"hits": []}})
    )
    store = OpenSearchVectorStore(client, "idx")
    store.keyword_search("a", 5)
    store.keyword_search("b", 5)
    assert [c[0] for c in calls] == ["GET", "POST", "POST"]


def test_an_index_built_before_hybrid_search_says_so_instead_of_matching_nothing():
    calls, client = recorder(lambda r: httpx.Response(200, json={"idx": {"mappings": {}}}))
    with pytest.raises(KeywordIndexMissingError):
        OpenSearchVectorStore(client, "idx").keyword_search("SKU-0013", 5)
    assert [c[0] for c in calls] == ["GET"]  # no BM25 query on a field that is not there


def test_keyword_search_failure_is_unavailable():
    _, client = recorder(lambda r: httpx.Response(503, json={}))
    with pytest.raises(KnowledgeBaseUnavailableError):
        OpenSearchVectorStore(client, "idx").keyword_search("x", 5)
