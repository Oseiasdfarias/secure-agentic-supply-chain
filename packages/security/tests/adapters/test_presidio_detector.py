"""Brazilian PII detection on realistic text built from the synthetic dataset."""

import json
from pathlib import Path

import pytest

from supplychain.security.pii.model import Finding, PiiType
from supplychain.security.pii.presidio_detector import PresidioDetector

DATA = Path(__file__).resolve().parents[4] / "data" / "generated"


def rows(name: str) -> list[dict]:
    return [json.loads(line) for line in (DATA / f"{name}.jsonl").read_text().splitlines()]


@pytest.fixture(scope="module")
def detector() -> PresidioDetector:
    return PresidioDetector()


def found(detector: PresidioDetector, text: str) -> list[tuple[PiiType, str]]:
    return [(f.kind, text[f.start : f.end]) for f in detector.detect(text)]


def kinds_of(findings: list[Finding], text: str, value: str) -> set[PiiType]:
    start = text.index(value)
    end = start + len(value)
    return {f.kind for f in findings if f.start <= start and end <= f.end}


def test_identifiers_are_always_found_with_the_right_type(detector):
    misses = []
    for c in rows("customers"):
        text = f"O cliente {c['name']}, CPF {c['cpf']}, telefone {c['phone']}, e-mail {c['email']}."
        findings = detector.detect(text)
        for value, kind in (
            (c["cpf"], PiiType.CPF),
            (c["phone"], PiiType.PHONE),
            (c["email"], PiiType.EMAIL),
        ):
            if kind not in kinds_of(findings, text, value):
                misses.append((kind, c["id"]))
    for d in rows("drivers"):
        text = f"Motorista {d['name']}, CNH {d['cnh']}, placa {d['plate']}, celular {d['phone']}."
        findings = detector.detect(text)
        for value, kind in (
            (d["cnh"], PiiType.CNH),
            (d["plate"], PiiType.PLATE),
            (d["phone"], PiiType.PHONE),
        ):
            if kind not in kinds_of(findings, text, value):
                misses.append((kind, d["id"]))
    for s in rows("suppliers"):
        text = f"Fornecedor de CNPJ {s['cnpj']}."
        if PiiType.CNPJ not in kinds_of(detector.detect(text), text, s["cnpj"]):
            misses.append((PiiType.CNPJ, s["id"]))
    assert misses == []


NAME_TEMPLATES = (  # one with a cue word, three without: the honest measure of name recall
    "Entregar para {name} amanhã.",
    "{name} pediu entrega ontem.",
    "Ontem {name} ligou reclamando do atraso.",
    "O pedido de {name} atrasou.",
)


def test_name_recall_across_sentence_shapes(detector, record_property):
    people = rows("customers") + rows("drivers")
    per_template = {}
    for template in NAME_TEMPLATES:
        hits = 0
        for p in people:
            text = template.format(name=p["name"])
            hits += PiiType.PERSON in kinds_of(detector.detect(text), text, p["name"])
        per_template[template] = round(hits / len(people), 3)
    record_property("name_recall", per_template)
    print("name recall:", per_template)
    mean = sum(per_template.values()) / len(per_template)
    assert mean >= 0.85
    assert min(per_template.values()) >= 0.60


def test_address_recall(detector):
    customers = rows("customers")
    hits = 0
    for c in customers:
        text = f"Entregar no endereço {c['address']}, {c['city']}."
        hits += PiiType.ADDRESS in kinds_of(detector.detect(text), text, c["address"])
    assert hits / len(customers) >= 0.90


@pytest.mark.parametrize(
    "text",
    ["CPF:52998224725.", "cpf 529.982.247-25", "meu CPF é 529.982.247-25!", "(CPF 529.982.247-25)"],
)
def test_cpf_in_context_variants(detector, text):
    assert any(kind is PiiType.CPF for kind, _ in found(detector, text))


def test_business_ids_are_not_pii(detector):
    text = (
        "SKU-0013 tem 8 unidades, pedido O0042 de 2026-05-03, fornecedor S014, cliente C001, motorista D001, "
        "total R$ 1.234,56 em 32 unidades, cupom DISC-ABC-1234."
    )
    assert found(detector, text) == []


def test_existing_tokens_are_not_pii(detector):
    assert found(detector, "pedidos do cliente <CPF_1> e de <PERSON_2>") == []


def test_cpf_vs_cnh_disambiguation(detector):
    # 08265916477 is both a valid CNH and a valid CPF (seen in the synthetic data)
    assert (PiiType.CNH, "08265916477") in found(detector, "a CNH dele é 08265916477")
    assert (PiiType.CPF, "08265916477") in found(detector, "o documento 08265916477")


@pytest.mark.parametrize(
    "text", ['{\n  "error": "invalid CPF"\n}', '{"results": [], "count": 0}', "{", "---"]
)
def test_json_punctuation_is_never_a_person(detector, text):
    assert found(detector, text) == []


@pytest.mark.parametrize(
    "text",
    [
        "cpf52998224725",
        "CPF529.982.247-25",
        "CPF 529982247-25",
        "CPF 529 982 247 25",
        "CPF 529-982-247-25",
        "id/52998224725",
        "cpf_52998224725",
        "CPF " + "".join(chr(0xFF10 + int(c)) if c.isdigit() else c for c in "529.982.247-25"),  # full-width
    ],
)
def test_more_cpf_shapes_are_detected(detector, text):
    assert any(kind is PiiType.CPF for kind, _ in found(detector, text)), text


def test_unformatted_mobile_is_detected(detector):
    assert any(kind is PiiType.PHONE for kind, _ in found(detector, "ligue 11987654321 amanhã"))
