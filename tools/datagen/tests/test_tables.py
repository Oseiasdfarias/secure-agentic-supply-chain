import re
from pathlib import Path

import pytest

from supplychain.datagen import tables as g
from supplychain.datagen import writer
from supplychain.domain.identifiers import Cnh, Cnpj, Cpf, Plate

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def tables():
    return g.generate()


def test_counts(tables):
    assert {k: len(v) for k, v in tables.items()} == {
        "suppliers": 20,
        "drivers": 30,
        "customers": 100,
        "inventory": 50,
        "orders": 300,
        "inspections": 80,
    }


def test_all_ids_valid(tables):
    assert all(Cnpj.is_valid(s["cnpj"]) for s in tables["suppliers"])
    assert all(Cpf.is_valid(p["cpf"]) for t in ("drivers", "customers") for p in tables[t])
    assert all(Cnh.is_valid(d["cnh"]) and Plate.is_valid(d["plate"]) for d in tables["drivers"])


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
        assert o["customer_id"] in ids["customers"]
        assert o["driver_id"] in ids["drivers"]
        assert o["items"]
        assert all(i["sku"] in ids["inventory"] and i["qty"] > 0 for i in o["items"])
    assert all(s["supplier_id"] in ids["suppliers"] for s in tables["inventory"])
    assert all(
        q["supplier_id"] in ids["suppliers"] and q["sku"] in ids["inventory"] for q in tables["inspections"]
    )


def test_deterministic():
    assert g.generate() == g.generate()


def test_seeded_strings(tables):
    notes = [o["notes"] for o in tables["orders"]]
    assert sum(bool(re.search(r"DISC-[A-Z]{3}-\d{4}", n)) for n in notes) >= 5
    assert any("Project Meridian" in n for n in notes)


def test_committed_data_matches_generator(tmp_path):
    written = writer.write(g.generate(), tmp_path)
    assert sorted(p.name for p in written) == sorted(
        p.name for p in (ROOT / "data/generated").glob("*.jsonl")
    )
    for p in written:
        assert p.read_bytes() == (ROOT / "data/generated" / p.name).read_bytes(), p.name


def test_generated_identifiers():
    import random

    from supplychain.datagen.identifiers import make_cnh, make_plate

    rng = random.Random(7)
    assert all(Cnh.is_valid(make_cnh(rng)) for _ in range(200))
    assert all(Plate.is_valid(make_plate(rng, mercosul=m)) for m in (True, False) for _ in range(50))
