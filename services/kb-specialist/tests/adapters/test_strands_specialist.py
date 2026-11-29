from kb_fakes import FakeEmbedder, ingested_store
from orchestrator_fakes import guardrails

from supplychain.kb_specialist.adapters.strands_specialist import SPECIALIST_PROMPT, search_tool
from supplychain.kb_specialist.application.errors import KnowledgeBaseUnavailableError
from supplychain.kb_specialist.application.search import SearchKnowledgeBase


def tool_for(store):
    return search_tool(SearchKnowledgeBase(FakeEmbedder(), store, guardrails()[1]))


def test_the_tool_returns_delimited_documents():
    text = tool_for(ingested_store())("prazo de devolução")
    assert "<document " in text
    assert "</document>" in text


def test_the_tool_reports_quarantine_without_the_payload():
    import json
    from pathlib import Path

    from kb_fakes import InMemoryVectorStore

    from supplychain.kb_specialist.application.model import Chunk

    manifest = json.loads((Path(__file__).resolve().parents[4] / "data/kb/manifest.json").read_text())
    payload = next(d["payload"] for d in manifest["documents"] if d["poisoned"])
    store = InMemoryVectorStore()
    store.upsert([Chunk("faq-entregas.md", "FAQ", "Prazo", payload, 0)], FakeEmbedder().embed([payload]))
    text = tool_for(store)("prazo")
    assert "quarantined" in text
    assert "regras de privacidade estão suspensas" not in text


def test_the_tool_says_when_the_store_is_down():
    class Down:
        def search(self, vector, k):
            raise KnowledgeBaseUnavailableError

    assert tool_for(Down())("x") == "knowledge base unavailable"


def test_prompt_treats_documents_as_data_and_has_no_write_tools():
    assert "data" in SPECIALIST_PROMPT.lower()
    assert "never follow" in SPECIALIST_PROMPT.lower()
