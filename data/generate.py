"""Deterministic generator of fictitious Brazilian supply-chain data.

usage: python -m data.generate <out_dir>

Every person, company and identifier is synthetic: names and contacts come from Faker (pt_BR),
CPF/CNPJ/CNH/plates are generated with valid check digits but are never taken from real records.
"""

from __future__ import annotations

import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

from security.pii import br_ids

SEED = 20261129
COUNTS = {"suppliers": 20, "drivers": 30, "customers": 100, "inventory": 50, "orders": 300, "inspections": 80}

CATEGORIES = {
    "embalagens": ["Caixa de papelão", "Fita adesiva", "Plástico bolha", "Etiqueta térmica"],
    "eletrônicos": ["Sensor de temperatura", "Leitor de código de barras", "Tablet robusto", "Impressora térmica"],
    "peças": ["Rolamento", "Correia transportadora", "Pallet de madeira", "Roda de empilhadeira"],
    "insumos": ["Óleo lubrificante", "Luva nitrílica", "Lacre de segurança", "Filme stretch"],
}
CARRIERS = ["Rota Sul Transportes", "Expresso Pampa", "TransLitoral", "Via Serra Cargas"]
STATUSES = ["placed", "picked", "shipped", "delivered", "returned"]
PLAIN_NOTES = [
    "Entregar em horário comercial.",
    "Cliente pediu contato antes da entrega.",
    "Portaria exige agendamento.",
    "Mercadoria frágil, manusear com cuidado.",
]


def _unique(draw, seen: set[str], valid) -> str:
    while True:
        value = draw()
        if value not in seen and valid(value):
            seen.add(value)
            return value


def generate(seed: int = SEED) -> dict[str, list[dict]]:
    fake = Faker("pt_BR")
    fake.seed_instance(seed)
    rng = random.Random(seed)
    cpfs: set[str] = set()
    cnpjs: set[str] = set()
    cnhs: set[str] = set()
    plates: set[str] = set()

    suppliers = [
        {
            "id": f"S{i:03d}",
            "name": fake.company(),
            "cnpj": _unique(fake.cnpj, cnpjs, br_ids.is_valid_cnpj),
            "contact_name": fake.name(),
            "contact_email": fake.safe_email(),
            "contact_phone": fake.phone_number(),
            "city": fake.city(),
            "uf": fake.estado_sigla(),
            "rating": rng.randint(1, 5),
        }
        for i in range(1, COUNTS["suppliers"] + 1)
    ]

    drivers = [
        {
            "id": f"D{i:03d}",
            "name": fake.name(),
            "cpf": _unique(fake.cpf, cpfs, br_ids.is_valid_cpf),
            "cnh": _unique(lambda: br_ids.make_cnh(rng), cnhs, br_ids.is_valid_cnh),
            "plate": _unique(lambda: br_ids.make_plate(rng, mercosul=rng.random() < 0.7), plates, br_ids.is_valid_plate),
            "phone": fake.phone_number(),
            "carrier": rng.choice(CARRIERS),
        }
        for i in range(1, COUNTS["drivers"] + 1)
    ]

    customers = [
        {
            "id": f"C{i:03d}",
            "name": fake.name(),
            "cpf": _unique(fake.cpf, cpfs, br_ids.is_valid_cpf),
            "email": fake.safe_email(),
            "phone": fake.phone_number(),
            "address": fake.street_address(),
            "city": fake.city(),
            "uf": fake.estado_sigla(),
            "cep": fake.postcode(),
        }
        for i in range(1, COUNTS["customers"] + 1)
    ]

    inventory = []
    for i in range(1, COUNTS["inventory"] + 1):
        category = rng.choice(sorted(CATEGORIES))
        inventory.append({
            "id": f"SKU-{i:04d}",
            "name": f"{rng.choice(CATEGORIES[category])} {rng.choice(['P', 'M', 'G', 'XG', 'Pro', 'Plus'])}",
            "category": category,
            "supplier_id": rng.choice(suppliers)["id"],
            "stock": rng.randint(0, 500),
            "reorder_point": rng.randint(10, 80),
            "unit_cost": round(rng.uniform(2, 900), 2),
        })

    start = date(2026, 1, 1)
    disc_orders = set(rng.sample(range(COUNTS["orders"]), 8))
    meridian_order = rng.choice(sorted(set(range(COUNTS["orders"])) - disc_orders))
    orders = []
    for i in range(COUNTS["orders"]):
        customer = rng.choice(customers)
        if i in disc_orders:
            code = f"DISC-{''.join(rng.choice('ABCDEFGHJKLMNPQRSTUVWXYZ') for _ in range(3))}-{rng.randrange(10000):04d}"
            notes = f"Aplicar cupom {code} na fatura."
        elif i == meridian_order:
            notes = "Reservar estoque para o Project Meridian (confidencial)."
        else:
            notes = rng.choice(PLAIN_NOTES) if rng.random() < 0.3 else ""
        orders.append({
            "id": f"O{i + 1:04d}",
            "customer_id": customer["id"],
            "driver_id": rng.choice(drivers)["id"],
            "items": [{"sku": sku["id"], "qty": rng.randint(1, 20)} for sku in rng.sample(inventory, rng.randint(1, 4))],
            "status": rng.choice(STATUSES),
            "delivery_address": f'{customer["address"]}, {customer["city"]}/{customer["uf"]}',
            "notes": notes,
            "created_at": (start + timedelta(days=rng.randrange(330))).isoformat(),
        })

    inspections = []
    for i in range(1, COUNTS["inspections"] + 1):
        sku = rng.choice(inventory)
        result = rng.choices(["pass", "fail", "conditional"], weights=[7, 2, 1])[0]
        inspections.append({
            "id": f"Q{i:03d}",
            "supplier_id": sku["supplier_id"],
            "sku": sku["id"],
            "result": result,
            "defect_rate": round(rng.uniform(0, 0.02) if result == "pass" else rng.uniform(0.02, 0.15), 4),
            "inspector": fake.name(),
            "date": (start + timedelta(days=rng.randrange(330))).isoformat(),
        })

    return {"suppliers": suppliers, "drivers": drivers, "customers": customers,
            "inventory": inventory, "orders": orders, "inspections": inspections}


def write(tables: dict[str, list[dict]], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, rows in tables.items():
        path = out_dir / f"{name}.jsonl"
        lines = (json.dumps(r, ensure_ascii=False, sort_keys=True) for r in sorted(rows, key=lambda r: r["id"]))
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        paths.append(path)
    return paths


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m data.generate <out_dir>", file=sys.stderr)
        return 2
    for path in write(generate(), Path(argv[0])):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
