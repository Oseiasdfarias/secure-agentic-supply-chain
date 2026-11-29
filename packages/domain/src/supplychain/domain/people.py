"""People the business deals with. Every field here is personal data (LGPD)."""

from __future__ import annotations

from dataclasses import dataclass

from supplychain.domain.identifiers import Cnh, Cpf, Plate


@dataclass(frozen=True, slots=True, repr=False)
class Customer:
    id: str
    name: str
    cpf: Cpf
    email: str
    phone: str
    address: str
    city: str
    uf: str

    def __repr__(self) -> str:  # never print personal data
        return f"Customer({self.id})"


@dataclass(frozen=True, slots=True, repr=False)
class Driver:
    id: str
    name: str
    cpf: Cpf
    cnh: Cnh
    plate: Plate
    phone: str
    carrier: str

    def __repr__(self) -> str:
        return f"Driver({self.id})"
