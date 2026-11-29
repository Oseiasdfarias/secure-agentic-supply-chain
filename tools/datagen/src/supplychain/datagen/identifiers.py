"""Random generation of identifiers that the domain value objects accept."""

from __future__ import annotations

import random

from supplychain.domain.identifiers import cnh_check_digits

_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def make_cnh(rng: random.Random) -> str:
    """11-digit CNH with valid check digits."""
    while True:
        base = "".join(str(rng.randrange(10)) for _ in range(9))
        dvs = cnh_check_digits(base)
        if dvs is not None and base != base[0] * 9:
            return f"{base}{dvs[0]}{dvs[1]}"


def make_plate(rng: random.Random, mercosul: bool = True) -> str:
    """Mercosul ``ABC1D23`` or old ``ABC-1234`` plate."""
    letters = "".join(rng.choice(_LETTERS) for _ in range(3))
    if mercosul:
        return f"{letters}{rng.randrange(10)}{rng.choice('ABCDEFGHIJ')}{rng.randrange(10)}{rng.randrange(10)}"
    return f"{letters}-{rng.randrange(10000):04d}"
