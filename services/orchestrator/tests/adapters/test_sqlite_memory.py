import sqlite3
import stat
from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest

from supplychain.orchestrator.adapters.sqlite_memory import SqliteMemoryStore
from supplychain.orchestrator.application.memory import MemoryRecord, Strategy, Turn, namespace

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(tmp_path, clock):
    return SqliteMemoryStore(tmp_path / "memory.sqlite3", "supply_chain_memory", timedelta(days=30), clock)


def record(ns: str, content: str, strategy: Strategy = Strategy.SEMANTIC) -> MemoryRecord:
    return MemoryRecord(ns, strategy, content, NOW)


def test_namespaces_follow_the_lab():
    assert namespace(Strategy.SEMANTIC, "a", "s") == "supplychain/user/a/semantic"
    assert namespace(Strategy.PREFERENCES, "a", "s") == "supplychain/user/a/preferences"
    assert namespace(Strategy.SUMMARY, "a", "s") == "supplychain/user/a/session/s/summary"


def test_events_round_trip_last_n_oldest_first(store):
    for i in range(3):
        store.create_event("a", "s1", [Turn("user", f"q{i}"), Turn("assistant", f"r{i}")])
    assert store.list_events("a", "s1", 4) == [
        Turn("user", "q1"),
        Turn("assistant", "r1"),
        Turn("user", "q2"),
        Turn("assistant", "r2"),
    ]
    assert store.list_events("a", "other", 10) == []


def test_expired_events_are_hidden_and_purged(store, clock):
    store.create_event("a", "s1", [Turn("user", "old")])
    clock.now = NOW + timedelta(days=31)
    store.create_event("a", "s1", [Turn("user", "new")])
    assert store.list_events("a", "s1", 10) == [Turn("user", "new")]
    assert store.purge_expired() == 1


def test_actor_isolation(store):
    store.create_event("analyst-client", "s1", [Turn("user", "segredo")])
    store.save_records([record(namespace(Strategy.PREFERENCES, "analyst-client", "s1"), "prefere tabelas")])
    assert store.list_events("supervisor-client", "s1", 10) == []
    assert store.retrieve_records(namespace(Strategy.PREFERENCES, "supervisor-client", "s1"), "", 5) == []


def test_records_are_deduplicated_and_ranked(store):
    ns = namespace(Strategy.SEMANTIC, "a", "s")
    store.save_records([record(ns, "O fornecedor S001 atrasa às sextas"), record(ns, "Prefere tabelas")])
    store.save_records([record(ns, "O fornecedor S001 atrasa às sextas")])
    found = store.retrieve_records(ns, "qual FORNECEDOR atrasa?", 5)
    assert [r.content for r in found] == ["O fornecedor S001 atrasa às sextas", "Prefere tabelas"]
    assert len(store.retrieve_records(ns, "", 1)) == 1


def test_content_is_stored_verbatim(store):
    ns = namespace(Strategy.SEMANTIC, "a", "s")
    store.save_records([record(ns, "x'); DROP TABLE records; --")])
    assert [r.content for r in store.retrieve_records(ns, "", 5)] == ["x'); DROP TABLE records; --"]


@pytest.mark.parametrize("bad", ["supply-chain", "", "Memory", "a b"])
def test_memory_id_like_agentcore(tmp_path, bad):
    with pytest.raises(ValueError, match="memory id"):
        SqliteMemoryStore(tmp_path / "m.sqlite3", bad, timedelta(days=30))


def test_expiry_range_like_agentcore(tmp_path):
    with pytest.raises(ValueError, match="expiry"):
        SqliteMemoryStore(tmp_path / "m.sqlite3", "m", timedelta(days=2))


def test_file_is_private(tmp_path):
    path = tmp_path / "sub" / "m.sqlite3"
    SqliteMemoryStore(path, "m", timedelta(days=30))
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.parametrize("actor", ["a/b", "{sessionId}", "", "x y"])
def test_namespace_rejects_actor_ids_that_could_reshape_it(actor):
    with pytest.raises(ValueError, match="actor id"):
        namespace(Strategy.SEMANTIC, actor, "s")


def test_purge_token_forgets_only_that_actors_mentions_of_that_token(store):
    ns = namespace(Strategy.SEMANTIC, "analyst-client", "s1")
    other_ns = namespace(Strategy.SEMANTIC, "supervisor-client", "s1")
    store.create_event("analyst-client", "s1", [Turn("user", "pedidos de <CPF_1>"), Turn("assistant", "ok")])
    store.create_event("analyst-client", "s2", [Turn("user", "e o <CPF_12>?")])  # a different token
    store.create_event("supervisor-client", "s1", [Turn("user", "pedidos de <CPF_1>")])  # another actor
    store.save_records(
        [record(ns, "o cliente <CPF_1> prefere frete aéreo"), record(ns, "<CPF_12> compra em lote")]
    )
    store.save_records([record(other_ns, "<CPF_1> é do Sul")])
    assert store.purge_token("analyst-client", "<CPF_1>") == 2  # one event, one record
    assert [t.text for t in store.list_events("analyst-client", "s1", 10)] == ["ok"]
    assert [t.text for t in store.list_events("analyst-client", "s2", 10)] == ["e o <CPF_12>?"]
    assert len(store.list_events("supervisor-client", "s1", 10)) == 1
    assert [r.content for r in store.retrieve_records(ns, "cliente", 10)] == ["<CPF_12> compra em lote"]
    assert len(store.retrieve_records(other_ns, "Sul", 10)) == 1


def test_purge_token_treats_underscore_literally(store):
    store.create_event("analyst-client", "s1", [Turn("user", "<CPF_1> e <CPFX1>")])
    assert store.purge_token("analyst-client", "<CPF_1>") == 1
    assert store.purge_token("analyst-client", "<CPF_1>") == 0  # idempotent


# P08: semantic recall and consolidation ------------------------------------------------------------------


class FakeEmbedder:
    """Vectors by hand: a text not in the table is an error, so an unexpected embedding call shows up."""

    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self.vectors = vectors
        self.calls: list[list[str]] = []
        self.down = False

    def embed(self, texts):
        self.calls.append(list(texts))
        if self.down:
            raise ConnectionError("ollama is down")
        return [self.vectors[t] for t in texts]


DELAY = "O fornecedor S001 atrasa as entregas às sextas"
DELAY_AGAIN = "As entregas do fornecedor S001 costumam atrasar na sexta"
OTHER_SUPPLIER = "O fornecedor S002 atrasa as entregas às sextas"
TABLES = "Prefere respostas em tabela"
QUESTION = "qual parceiro demora?"  # no word in common with DELAY
VECTORS = {
    DELAY: [1.0, 0.0, 0.0],
    DELAY_AGAIN: [0.99, 0.14, 0.0],
    OTHER_SUPPLIER: [0.99, 0.0, 0.14],
    TABLES: [0.0, 1.0, 0.0],
    QUESTION: [0.9, 0.1, 0.0],
}
NS = namespace(Strategy.SEMANTIC, "a", "s")


@pytest.fixture
def embedder():
    return FakeEmbedder(dict(VECTORS))


@pytest.fixture
def semantic(tmp_path, clock, embedder):
    return SqliteMemoryStore(
        tmp_path / "memory.sqlite3", "m", timedelta(days=30), clock, embedder=embedder, embedder_name="bge-m3"
    )


def contents(store, query="", top_k=10):
    return [r.content for r in store.retrieve_records(NS, query, top_k)]


def vector_rows(tmp_path) -> int:
    with closing(sqlite3.connect(tmp_path / "memory.sqlite3")) as db:
        return db.execute("SELECT count(*) FROM record_vectors").fetchone()[0]


def test_recall_ranks_by_meaning_not_by_shared_words(semantic):
    semantic.save_records([record(NS, DELAY)])
    semantic.save_records([record(NS, TABLES)])  # newer: lexical ranking would put it first (no overlap)
    assert contents(semantic, QUESTION) == [DELAY, TABLES]


def test_a_paraphrase_updates_the_stored_fact(semantic):
    semantic.save_records([record(NS, DELAY)])
    semantic.save_records([record(NS, DELAY_AGAIN)])
    assert contents(semantic) == [DELAY_AGAIN]


def test_a_similar_fact_about_another_supplier_is_kept_apart(semantic):
    semantic.save_records([record(NS, DELAY)])
    semantic.save_records([record(NS, OTHER_SUPPLIER)])
    assert sorted(contents(semantic)) == sorted([DELAY, OTHER_SUPPLIER])


def test_consolidation_inside_one_batch(semantic, tmp_path):
    semantic.save_records([record(NS, DELAY), record(NS, DELAY_AGAIN)])
    assert contents(semantic) == [DELAY_AGAIN]
    assert vector_rows(tmp_path) == 1


def test_consolidation_stays_inside_the_namespace(semantic):
    other = namespace(Strategy.SEMANTIC, "b", "s")
    semantic.save_records([record(NS, DELAY)])
    semantic.save_records([record(other, DELAY_AGAIN)])
    assert contents(semantic) == [DELAY]


def test_saving_the_same_fact_again_keeps_one_row(semantic, tmp_path):
    semantic.save_records([record(NS, DELAY)])
    semantic.save_records([record(NS, DELAY)])
    assert contents(semantic) == [DELAY]
    assert vector_rows(tmp_path) == 1


def test_erasure_removes_the_vector_with_the_record(semantic, tmp_path, embedder):
    secret = "o cliente <CPF_1> prefere frete aéreo"
    embedder.vectors[secret] = [0.0, 0.0, 1.0]
    semantic.save_records([record(NS, secret)])
    semantic.save_records([record(NS, TABLES)])
    assert vector_rows(tmp_path) == 2
    assert semantic.purge_token("a", "<CPF_1>") == 1
    assert vector_rows(tmp_path) == 1
    assert contents(semantic) == [TABLES]


def test_embedder_down_at_save_stores_the_fact_and_recall_backfills(semantic, embedder, tmp_path):
    embedder.down = True
    semantic.save_records([record(NS, DELAY)])
    semantic.save_records([record(NS, TABLES)])
    assert vector_rows(tmp_path) == 0
    embedder.down = False
    assert contents(semantic, QUESTION) == [DELAY, TABLES]
    assert vector_rows(tmp_path) == 2


def test_embedder_down_at_recall_falls_back_to_words(semantic, embedder):
    semantic.save_records([record(NS, DELAY)])
    semantic.save_records([record(NS, TABLES)])
    embedder.down = True
    assert contents(semantic, "respostas em tabela?") == [TABLES, DELAY]
    assert contents(semantic, QUESTION) == [TABLES, DELAY]  # no overlap: newest first, as before P08


def test_an_empty_query_is_newest_first_without_embedding(semantic, embedder):
    semantic.save_records([record(NS, DELAY)])
    semantic.save_records([record(NS, TABLES)])
    embedder.calls.clear()
    assert contents(semantic) == [TABLES, DELAY]
    assert embedder.calls == []


def test_vectors_of_another_model_are_re_embedded(tmp_path, clock, embedder):
    path = tmp_path / "memory.sqlite3"
    old = SqliteMemoryStore(
        path, "m", timedelta(days=30), clock, embedder=embedder, embedder_name="old-model"
    )
    old.save_records([record(NS, DELAY)])
    embedder.calls.clear()
    new = SqliteMemoryStore(path, "m", timedelta(days=30), clock, embedder=embedder, embedder_name="bge-m3")
    assert contents(new, QUESTION) == [DELAY]
    assert any(DELAY in call for call in embedder.calls)
    assert vector_rows(tmp_path) == 1  # replaced, not added


def test_a_store_from_before_p08_gets_its_vectors_at_recall(tmp_path, clock, embedder):
    path = tmp_path / "memory.sqlite3"
    SqliteMemoryStore(path, "m", timedelta(days=30), clock).save_records([record(NS, DELAY)])
    store = SqliteMemoryStore(path, "m", timedelta(days=30), clock, embedder=embedder, embedder_name="bge-m3")
    assert contents(store, QUESTION) == [DELAY]
    assert vector_rows(tmp_path) == 1


def test_consolidating_into_text_a_vectorless_record_already_holds_merges_them(semantic, embedder):
    embedder.down = True
    semantic.save_records([record(NS, DELAY_AGAIN)])  # stored without a vector
    embedder.down = False
    semantic.save_records([record(NS, DELAY)])  # vectorized; the vectorless row is not a candidate
    semantic.save_records([record(NS, DELAY_AGAIN)])  # consolidates with DELAY: the text the other row holds
    assert contents(semantic) == [DELAY_AGAIN]
    assert vector_rows(semantic._path.parent) == 1
