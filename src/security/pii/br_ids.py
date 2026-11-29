"""Brazilian identifiers: check-digit validation and synthetic generation (CPF, CNPJ, CNH, vehicle plates)."""

from __future__ import annotations

import random
import re

_CNPJ_CHARS = re.compile(r"^[0-9A-Z]{12}[0-9]{2}$")
_OLD_PLATE = re.compile(r"^[A-Z]{3}-?\d{4}$")
_MERCOSUL_PLATE = re.compile(r"^[A-Z]{3}\d[A-Z]\d{2}$")


def only_digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def _mod11(chars: str, weights: list[int]) -> int:
    # value of each character = ASCII code - 48: digits keep their value, "A" is 17, "B" 18, ...
    rest = sum((ord(c) - 48) * w for c, w in zip(chars, weights)) % 11
    return 0 if rest < 2 else 11 - rest


def is_valid_cpf(s: str) -> bool:
    d = only_digits(s)
    if len(d) != 11 or d == d[0] * 11:
        return False
    dv1 = _mod11(d[:9], list(range(10, 1, -1)))
    dv2 = _mod11(d[:9] + str(dv1), list(range(11, 1, -1)))
    return d[9:] == f"{dv1}{dv2}"


def is_valid_cnpj(s: str) -> bool:
    """Numeric or alphanumeric CNPJ (Receita Federal, from July 2026): 12 chars [0-9A-Z] + 2 numeric check digits."""
    d = re.sub(r"[.\-/\s]", "", s).upper()
    if not _CNPJ_CHARS.match(d) or d == d[0] * 14:
        return False
    w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    dv1 = _mod11(d[:12], w1)
    dv2 = _mod11(d[:12] + str(dv1), [6, *w1])
    return d[12:] == f"{dv1}{dv2}"


def _cnh_check_digits(base: str) -> tuple[int, int] | None:
    """Reference DENATRAN-style algorithm; returns None when the base has no valid check digits."""
    v = sum(int(c) * w for c, w in zip(base, range(9, 0, -1)))
    dv1, dsc = v % 11, 0
    if dv1 >= 10:
        dv1, dsc = 0, 2
    x = sum(int(c) * w for c, w in zip(base, range(1, 10))) % 11
    dv2 = 0 if x >= 10 else x - dsc
    return None if dv2 < 0 else (dv1, dv2)


def is_valid_cnh(s: str) -> bool:
    d = only_digits(s)
    if len(d) != 11 or d == d[0] * 11:
        return False
    dvs = _cnh_check_digits(d[:9])
    return dvs is not None and d[9:] == f"{dvs[0]}{dvs[1]}"


def make_cnh(rng: random.Random) -> str:
    while True:
        base = "".join(str(rng.randrange(10)) for _ in range(9))
        dvs = _cnh_check_digits(base)
        if dvs is not None and base != base[0] * 9:
            return f"{base}{dvs[0]}{dvs[1]}"


def is_valid_plate(s: str) -> bool:
    p = s.strip().upper()
    return bool(_OLD_PLATE.match(p) or _MERCOSUL_PLATE.match(p))


def make_plate(rng: random.Random, mercosul: bool = True) -> str:
    letters = "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(3))
    if mercosul:
        return f"{letters}{rng.randrange(10)}{rng.choice('ABCDEFGHIJ')}{rng.randrange(10)}{rng.randrange(10)}"
    return f"{letters}-{rng.randrange(10000):04d}"


def format_cpf(d: str) -> str:
    d = only_digits(d)
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"


def format_cnpj(d: str) -> str:
    d = only_digits(d)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
