import stat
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
