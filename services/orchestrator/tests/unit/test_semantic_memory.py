import pytest

from supplychain.orchestrator.application.memory import SIMILAR, consolidates, cosine, identifiers


def test_threshold_is_the_measured_one():
    assert SIMILAR == 0.92  # measured: different facts reach 0.901, paraphrases start at 0.925


def test_cosine():
    assert cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine([1.0, 0.0], [0.0, 2.0]) == pytest.approx(0.0)
    assert cosine([0.0, 0.0], [1.0, 0.0]) == 0.0  # a zero vector is similar to nothing


def test_identifiers_are_codes_tokens_and_names_past_the_sentence_start():
    assert identifiers("O fornecedor S001 atrasa o SKU-0013") == {"s001", "sku-0013"}
    assert identifiers("Avisar <PERSON_12> antes de 2026") == {"person_12", "2026"}
    assert identifiers("O armazém de Campinas recebe às sextas. Depois vai a Sorocaba") == {
        "campinas",
        "sorocaba",
    }
    assert identifiers("Prefere respostas em tabela") == frozenset()


def test_a_paraphrase_about_the_same_thing_consolidates():
    old = "O fornecedor S001 atrasa as entregas às sextas-feiras"
    new = "As entregas do fornecedor S001 costumam atrasar na sexta"
    assert consolidates(0.97, new, old)


def test_a_similar_fact_about_another_entity_does_not():
    # bge-m3 scores these 0.93: the vector alone would merge two suppliers into one
    old = "O fornecedor S001 atrasa as entregas às sextas-feiras"
    new = "O fornecedor S002 atrasa as entregas às sextas-feiras"
    assert not consolidates(0.93, new, old)


def test_below_the_threshold_does_not():
    assert not consolidates(0.91, "prefere tabelas", "prefere tabelas")
    assert consolidates(0.92, "prefere tabelas", "prefere tabelas")
