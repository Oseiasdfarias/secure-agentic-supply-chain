from supplychain.orchestrator.adapters.llm_extractor import (
    MAX_ITEM_CHARS,
    MAX_ITEMS,
    LlmMemoryExtractor,
    parse_extraction,
    transcript,
)
from supplychain.orchestrator.application.memory import Strategy, Turn


def test_parse_reads_the_three_strategies():
    text = "FACT: Acompanha o fornecedor S001\nPREFERENCE: relatórios detalhados\nSUMMARY: pediu estoque"
    assert parse_extraction(text) == [
        (Strategy.SEMANTIC, "Acompanha o fornecedor S001"),
        (Strategy.PREFERENCES, "relatórios detalhados"),
        (Strategy.SUMMARY, "pediu estoque"),
    ]


def test_parse_ignores_malformed_lines():
    text = "Sure! Here you go:\n- PREFERENCE: tabelas\nfact:  \nOPINION: x\n```\nPREFERENCE:curto\n"
    assert parse_extraction(text) == [(Strategy.PREFERENCES, "tabelas"), (Strategy.PREFERENCES, "curto")]


def test_parse_caps_count_and_length():
    text = "\n".join(f"FACT: {'x' * 1000}" for _ in range(50))
    items = parse_extraction(text)
    assert len(items) == MAX_ITEMS
    assert all(len(t) == MAX_ITEM_CHARS for _, t in items)


def test_transcript_labels_turns():
    assert transcript([Turn("user", "oi"), Turn("assistant", "olá")]) == "USER: oi\nASSISTANT: olá"


def test_extract_asks_once_with_the_transcript():
    asked: list[str] = []

    def ask(prompt: str) -> str:
        asked.append(prompt)
        return "PREFERENCE: tabelas"

    extractor = LlmMemoryExtractor(model=None, ask=ask)
    assert extractor.extract([Turn("user", "prefiro tabelas")]) == [(Strategy.PREFERENCES, "tabelas")]
    assert asked == ["USER: prefiro tabelas"]


def test_parse_never_reads_the_next_line_as_a_value():
    assert parse_extraction("FACT:  \nSUMMARY: x") == [(Strategy.SUMMARY, "x")]
