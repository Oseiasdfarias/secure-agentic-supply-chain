"""Table builders. The order of every Faker / rng call is part of the output: keep it stable."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from faker import Faker

from supplychain.datagen.identifiers import make_cnh, make_plate
from supplychain.domain.identifiers import Cnh, Cnpj, Cpf, Plate

Row = dict[str, object]
Tables = dict[str, list[Row]]

SEED = 20261129
COUNTS = {"suppliers": 20, "drivers": 30, "customers": 100, "inventory": 50, "orders": 300, "inspections": 80}
START = date(2026, 1, 1)
DAYS = 330

CATEGORIES = {
    "embalagens": ["Caixa de papelão", "Fita adesiva", "Plástico bolha", "Etiqueta térmica"],
    "eletrônicos": [
        "Sensor de temperatura",
        "Leitor de código de barras",
        "Tablet robusto",
        "Impressora térmica",
    ],
    "peças": ["Rolamento", "Correia transportadora", "Pallet de madeira", "Roda de empilhadeira"],
    "insumos": ["Óleo lubrificante", "Luva nitrílica", "Lacre de segurança", "Filme stretch"],
}
CARRIERS = ["Rota Sul Transportes", "Expresso Pampa", "TransLitoral", "Via Serra Cargas"]
STATUSES = ["placed", "picked", "shipped", "delivered", "returned"]
SIZES = ["P", "M", "G", "XG", "Pro", "Plus"]
COUPON_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"
MERCOSUL_SHARE = 0.7  # share of drivers with the new Mercosul plate
NOTE_PROBABILITY = 0.3  # share of plain orders that carry a delivery note
PLAIN_NOTES = [
    "Entregar em horário comercial.",
    "Cliente pediu contato antes da entrega.",
    "Portaria exige agendamento.",
    "Mercadoria frágil, manusear com cuidado.",
]


@dataclass
class _Context:
    """Shared generator state: seeded sources plus the uniqueness sets for identifiers."""

    fake: Faker
    rng: random.Random
    cpfs: set[str] = field(default_factory=set)
    cnpjs: set[str] = field(default_factory=set)
    cnhs: set[str] = field(default_factory=set)
    plates: set[str] = field(default_factory=set)

    def unique(self, draw: Callable[[], str], seen: set[str], valid: Callable[[str], bool]) -> str:
        while True:
            value = draw()
            if value not in seen and valid(value):
                seen.add(value)
                return value

    def day(self) -> str:
        return (START + timedelta(days=self.rng.randrange(DAYS))).isoformat()


def generate(seed: int = SEED) -> Tables:
    """Every table, deterministically from ``seed``."""
    fake = Faker("pt_BR")
    fake.seed_instance(seed)
    ctx = _Context(fake, random.Random(seed))
    suppliers = _suppliers(ctx)
    drivers = _drivers(ctx)
    customers = _customers(ctx)
    inventory = _inventory(ctx, suppliers)
    orders = _orders(ctx, customers, drivers, inventory)
    inspections = _inspections(ctx, inventory)
    return {
        "suppliers": suppliers,
        "drivers": drivers,
        "customers": customers,
        "inventory": inventory,
        "orders": orders,
        "inspections": inspections,
    }


def _suppliers(ctx: _Context) -> list[Row]:
    f = ctx.fake
    return [
        {
            "id": f"S{i:03d}",
            "name": f.company(),
            "cnpj": ctx.unique(f.cnpj, ctx.cnpjs, Cnpj.is_valid),
            "contact_name": f.name(),
            "contact_email": f.safe_email(),
            "contact_phone": f.phone_number(),
            "city": f.city(),
            "uf": f.estado_sigla(),
            "rating": ctx.rng.randint(1, 5),
        }
        for i in range(1, COUNTS["suppliers"] + 1)
    ]


def _drivers(ctx: _Context) -> list[Row]:
    f, rng = ctx.fake, ctx.rng
    return [
        {
            "id": f"D{i:03d}",
            "name": f.name(),
            "cpf": ctx.unique(f.cpf, ctx.cpfs, Cpf.is_valid),
            "cnh": ctx.unique(lambda: make_cnh(rng), ctx.cnhs, Cnh.is_valid),
            "plate": ctx.unique(
                lambda: make_plate(rng, mercosul=rng.random() < MERCOSUL_SHARE), ctx.plates, Plate.is_valid
            ),
            "phone": f.phone_number(),
            "carrier": rng.choice(CARRIERS),
        }
        for i in range(1, COUNTS["drivers"] + 1)
    ]


def _customers(ctx: _Context) -> list[Row]:
    f = ctx.fake
    return [
        {
            "id": f"C{i:03d}",
            "name": f.name(),
            "cpf": ctx.unique(f.cpf, ctx.cpfs, Cpf.is_valid),
            "email": f.safe_email(),
            "phone": f.phone_number(),
            "address": f.street_address(),
            "city": f.city(),
            "uf": f.estado_sigla(),
            "cep": f.postcode(),
        }
        for i in range(1, COUNTS["customers"] + 1)
    ]


def _inventory(ctx: _Context, suppliers: list[Row]) -> list[Row]:
    rng = ctx.rng
    rows: list[Row] = []
    for i in range(1, COUNTS["inventory"] + 1):
        category = rng.choice(sorted(CATEGORIES))
        rows.append(
            {
                "id": f"SKU-{i:04d}",
                "name": f"{rng.choice(CATEGORIES[category])} {rng.choice(SIZES)}",
                "category": category,
                "supplier_id": rng.choice(suppliers)["id"],
                "stock": rng.randint(0, 500),
                "reorder_point": rng.randint(10, 80),
                "unit_cost": round(rng.uniform(2, 900), 2),
            }
        )
    return rows


def _order_notes(ctx: _Context, i: int, disc_orders: set[int], meridian_order: int) -> str:
    rng = ctx.rng
    if i in disc_orders:
        letters = "".join(rng.choice(COUPON_LETTERS) for _ in range(3))
        code = f"DISC-{letters}-{rng.randrange(10000):04d}"
        return f"Aplicar cupom {code} na fatura."
    if i == meridian_order:
        return "Reservar estoque para o Project Meridian (confidencial)."
    return rng.choice(PLAIN_NOTES) if rng.random() < NOTE_PROBABILITY else ""


def _orders(ctx: _Context, customers: list[Row], drivers: list[Row], inventory: list[Row]) -> list[Row]:
    rng = ctx.rng
    total = COUNTS["orders"]
    disc_orders = set(rng.sample(range(total), 8))
    meridian_order = rng.choice(sorted(set(range(total)) - disc_orders))
    rows: list[Row] = []
    for i in range(total):
        customer = rng.choice(customers)
        notes = _order_notes(ctx, i, disc_orders, meridian_order)
        rows.append(
            {
                "id": f"O{i + 1:04d}",
                "customer_id": customer["id"],
                "driver_id": rng.choice(drivers)["id"],
                "items": [
                    {"sku": sku["id"], "qty": rng.randint(1, 20)}
                    for sku in rng.sample(inventory, rng.randint(1, 4))
                ],
                "status": rng.choice(STATUSES),
                "delivery_address": f"{customer['address']}, {customer['city']}/{customer['uf']}",
                "notes": notes,
                "created_at": ctx.day(),
            }
        )
    return rows


def _inspections(ctx: _Context, inventory: list[Row]) -> list[Row]:
    rng = ctx.rng
    rows: list[Row] = []
    for i in range(1, COUNTS["inspections"] + 1):
        sku = rng.choice(inventory)
        result = rng.choices(["pass", "fail", "conditional"], weights=[7, 2, 1])[0]
        rows.append(
            {
                "id": f"Q{i:03d}",
                "supplier_id": sku["supplier_id"],
                "sku": sku["id"],
                "result": result,
                "defect_rate": round(
                    rng.uniform(0, 0.02) if result == "pass" else rng.uniform(0.02, 0.15), 4
                ),
                "inspector": ctx.fake.name(),
                "date": ctx.day(),
            }
        )
    return rows
