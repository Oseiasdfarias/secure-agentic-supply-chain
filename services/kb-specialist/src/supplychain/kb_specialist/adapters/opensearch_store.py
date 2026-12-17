"""VectorStore on OpenSearch k-NN, with the exact mapping the lab's Bedrock knowledge base used on AOSS.

Plain HTTP (httpx) instead of the SDK: three calls (index, bulk, search) are easier to read than a client.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import httpx

from supplychain.kb_specialist.application.errors import (
    KeywordIndexMissingError,
    KnowledgeBaseUnavailableError,
)
from supplychain.kb_specialist.application.model import Chunk

VECTOR_FIELD = "bedrock-kb-vector"
TEXT_FIELD = "AMAZON_BEDROCK_TEXT_CHUNK"
METADATA_FIELD = "AMAZON_BEDROCK_METADATA"
# P09: what BM25 searches, the same text the embedding saw (title, heading, body), with Portuguese stopwords
# and stemming; the Bedrock fields above stay as the lab defined them
KEYWORD_FIELD = "kb_search_text"
DIMENSIONS = 1024  # Titan Text Embeddings V2 in the lab; bge-m3 locally

INDEX_BODY: dict[str, Any] = {
    "settings": {"index": {"knn": True, "number_of_shards": 1, "number_of_replicas": 0}},
    "mappings": {
        "properties": {
            VECTOR_FIELD: {
                "type": "knn_vector",
                "dimension": DIMENSIONS,
                "method": {"name": "hnsw", "engine": "faiss", "space_type": "innerproduct"},
            },
            TEXT_FIELD: {"type": "text"},
            METADATA_FIELD: {"type": "object", "enabled": False},
            KEYWORD_FIELD: {"type": "text", "analyzer": "brazilian"},
        }
    },
}


class OpenSearchVectorStore:
    def __init__(self, client: httpx.Client, index: str) -> None:
        self._client = client
        self._index = index
        self._keyword_field_seen = False  # checked until found; an old index gains it only by re-ingesting

    def _call(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.HTTPError as e:
            raise KnowledgeBaseUnavailableError from e
        if response.status_code >= 500:  # noqa: PLR2004 - server-side failure
            raise KnowledgeBaseUnavailableError
        return response

    def ensure_index(self) -> None:
        if self._call("HEAD", f"/{self._index}").status_code == httpx.codes.NOT_FOUND:
            created = self._call("PUT", f"/{self._index}", json=INDEX_BODY)
            if created.is_error:
                raise KnowledgeBaseUnavailableError

    def replace_all(self) -> None:
        if self._call("DELETE", f"/{self._index}").status_code not in (200, 404):
            raise KnowledgeBaseUnavailableError
        created = self._call("PUT", f"/{self._index}", json=INDEX_BODY)
        if created.is_error:
            raise KnowledgeBaseUnavailableError

    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[list[float]]) -> None:
        lines: list[str] = []
        for chunk, vector in zip(chunks, vectors, strict=True):
            lines.append(json.dumps({"index": {"_index": self._index, "_id": chunk.id}}))
            metadata = {
                "source": chunk.source,
                "title": chunk.title,
                "heading": chunk.heading,
                "position": chunk.position,
                "flagged": chunk.flagged,
            }
            searchable = f"{chunk.title}\n{chunk.heading}\n{chunk.text}"
            document = {VECTOR_FIELD: vector, TEXT_FIELD: chunk.text, METADATA_FIELD: metadata}
            lines.append(json.dumps({**document, KEYWORD_FIELD: searchable}))
        body = "\n".join(lines) + "\n"
        response = self._call(
            "POST",
            "/_bulk",
            content=body,
            headers={"Content-Type": "application/x-ndjson"},
            params={"refresh": "true"},
        )
        if response.is_error or response.json().get("errors"):
            raise KnowledgeBaseUnavailableError

    def search(self, vector: list[float], k: int) -> list[Chunk]:
        return self._query({"knn": {VECTOR_FIELD: {"vector": vector, "k": k}}}, k)

    def keyword_search(self, query: str, k: int) -> list[Chunk]:
        """BM25 (P09): codes, names and numbers that an embedding represents poorly.

        An index built before P09 has no keyword field, and a match on it finds nothing without an error:
        that would turn hybrid search into vector search unnoticed, so it is reported instead."""
        if not self._keyword_field_seen:
            mapping = self._call("GET", f"/{self._index}/_mapping/field/{KEYWORD_FIELD}")
            if mapping.is_error:
                raise KnowledgeBaseUnavailableError
            if not any(KEYWORD_FIELD in v.get("mappings", {}) for v in mapping.json().values()):
                raise KeywordIndexMissingError
            self._keyword_field_seen = True
        return self._query({"match": {KEYWORD_FIELD: {"query": query}}}, k)

    def _query(self, query: dict[str, Any], k: int) -> list[Chunk]:
        body = {"size": k, "query": query, "_source": [TEXT_FIELD, METADATA_FIELD]}
        response = self._call("POST", f"/{self._index}/_search", json=body)
        if response.is_error:
            raise KnowledgeBaseUnavailableError
        chunks: list[Chunk] = []
        for hit in response.json()["hits"]["hits"]:
            source = hit["_source"]
            meta = source.get(METADATA_FIELD, {})
            chunks.append(
                Chunk(
                    meta.get("source", ""),
                    meta.get("title", ""),
                    meta.get("heading", ""),
                    source[TEXT_FIELD],
                    meta.get("position", 0),
                    flagged=bool(meta.get("flagged", False)),
                )
            )
        return chunks
