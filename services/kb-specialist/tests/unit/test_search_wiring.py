import pytest

from supplychain.kb_specialist.adapters.llm_reranker import OllamaListwiseReranker
from supplychain.kb_specialist.main import Settings, search_of, store_and_embedder


def built(**overrides):
    s = Settings(_env_file=None, **overrides)
    store, embedder = store_and_embedder(s)
    return store, search_of(s, store, embedder)


def test_hybrid_by_default_and_no_reranker():
    store, search = built()
    assert search._keywords is store
    assert search._reranker is None


def test_vector_only_and_the_llm_reranker_can_be_chosen():
    _, search = built(kb_hybrid=False, kb_reranker="llm", kb_reranker_model="aya-expanse:8b")
    assert search._keywords is None
    assert isinstance(search._reranker, OllamaListwiseReranker)
    assert search._reranker._model == "aya-expanse:8b"


def test_an_unknown_reranker_is_refused():
    with pytest.raises(ValueError, match="KB_RERANKER"):
        built(kb_reranker="cohere")
