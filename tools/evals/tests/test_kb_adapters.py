from supplychain.evals.kb import CachedEmbedder, ExactVectorStore
from supplychain.kb_specialist.application.model import Chunk


class CountingEmbedder:
    def __init__(self):
        self.calls = []

    def embed(self, texts):
        self.calls.append(list(texts))
        return [[float(len(t)), 1.0] for t in texts]


def test_cache_embeds_each_text_once_across_instances(tmp_path):
    inner = CountingEmbedder()
    cache = tmp_path / "e.json"
    assert CachedEmbedder(inner, cache, "m").embed(["a", "bb", "a"]) == [[1.0, 1.0], [2.0, 1.0], [1.0, 1.0]]
    assert CachedEmbedder(inner, cache, "m").embed(["bb", "ccc"]) == [[2.0, 1.0], [3.0, 1.0]]
    assert inner.calls == [["a", "bb"], ["ccc"]]
    CachedEmbedder(inner, cache, "other").embed(["a"])  # the model is part of the key
    assert inner.calls[-1] == ["a"]


def test_exact_store_returns_nearest_first_and_replaces():
    store = ExactVectorStore()
    a, b = Chunk("a.md", "A", "h", "x"), Chunk("b.md", "B", "h", "y")
    store.upsert([a, b], [[1.0, 0.0], [0.0, 1.0]])
    assert store.search([0.2, 0.9], 1) == [b]
    assert store.search([1.0, 0.0], 2) == [a, b]
    store.replace_all()
    assert len(store) == 0
