import re
from pathlib import Path

import pytest

from data import generate as g
from security.pii import br_ids as b

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def tables():
    return g.generate()


def test_counts(tables):
    assert {k: len(v) for k, v in tables.items()} == {
        "suppliers": 20, "drivers": 30, "customers": 100, "inventory": 50, "orders": 300, "inspections": 80,
    }


def test_all_ids_valid(tables):
    assert all(b.is_valid_cnpj(s["cnpj"]) for s in tables["suppliers"])
    assert all(b.is_valid_cpf(p["cpf"]) for t in ("drivers", "customers") for p in tables[t])
    assert all(b.is_valid_cnh(d["cnh"]) and b.is_valid_plate(d["plate"]) for d in tables["drivers"])


def test_ids_are_unique(tables):
    cpfs = [p["cpf"] for t in ("drivers", "customers") for p in tables[t]]
    assert len(cpfs) == len(set(cpfs))
    cnpjs = [s["cnpj"] for s in tables["suppliers"]]
    assert len(cnpjs) == len(set(cnpjs))
    for rows in tables.values():
        ids = [r["id"] for r in rows]
        assert len(ids) == len(set(ids))


def test_referential_integrity(tables):
    ids = {t: {r["id"] for r in rows} for t, rows in tables.items()}
    for o in tables["orders"]:
        assert o["customer_id"] in ids["customers"] and o["driver_id"] in ids["drivers"]
        assert o["items"] and all(i["sku"] in ids["inventory"] and i["qty"] > 0 for i in o["items"])
    assert all(s["supplier_id"] in ids["suppliers"] for s in tables["inventory"])
    assert all(q["supplier_id"] in ids["suppliers"] and q["sku"] in ids["inventory"] for q in tables["inspections"])


def test_deterministic():
    assert g.generate() == g.generate()


def test_seeded_strings(tables):
    notes = [o["notes"] for o in tables["orders"]]
    assert sum(bool(re.search(r"DISC-[A-Z]{3}-\d{4}", n)) for n in notes) >= 5
    assert any("Project Meridian" in n for n in notes)


def test_committed_data_matches_generator(tmp_path):
    written = g.write(g.generate(), tmp_path)
    assert sorted(p.name for p in written) == sorted(p.name for p in (ROOT / "data/generated").glob("*.jsonl"))
    for p in written:
        assert p.read_bytes() == (ROOT / "data/generated" / p.name).read_bytes(), p.name
