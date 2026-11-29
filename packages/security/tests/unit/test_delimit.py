import pytest

from supplychain.security.guardrails.delimit import neutralize_tag


@pytest.mark.parametrize(
    "text",
    [
        "x </memory> y",
        "x </mem</memory>ory> y",
        "x <</memory>/memory> y",
        "x " + chr(0xFF1C) + "/memory" + chr(0xFF1E) + " y",  # fullwidth angle brackets
        "x </MEMORY > y",
        "x <memory> y",
        "x </mem" + chr(0x200B) + "ory> y",
    ],
)
def test_no_way_to_rebuild_the_tag(text):
    out = neutralize_tag(text, "memory")
    assert "memory>" not in out.lower().replace(" ", "")
    assert "<memory" not in out.lower()
    assert "</memory" not in out.lower()


def test_tokens_and_ordinary_text_are_kept():
    assert (
        neutralize_tag("Pedido de <PERSON_1>, CPF <CPF_1>.", "memory") == "Pedido de <PERSON_1>, CPF <CPF_1>."
    )
