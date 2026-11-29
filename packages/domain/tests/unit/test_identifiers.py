import random

import pytest

from supplychain.domain.errors import InvalidIdentifierError
from supplychain.domain.identifiers import Cnh, Cnpj, Cpf, Plate


@pytest.mark.parametrize("value", ["529.982.247-25", "52998224725"])
def test_cpf_accepts_both_formats(value):
    assert Cpf.is_valid(value)


@pytest.mark.parametrize(
    "value", ["529.982.247-24", "111.111.111-11", "00000000000", "5299822472", "529982247251"]
)
def test_cpf_rejects_invalid(value):
    assert not Cpf.is_valid(value)


@pytest.mark.parametrize(
    "value", ["(52) 99822-4725", "CPF 529.982.247-25", "529 982 247 25", "529.982.24725"]
)
def test_cpf_rejects_non_canonical(value):
    assert not Cpf.is_valid(value)


@pytest.mark.parametrize(
    "value", ["11.222.333/0001-81", "11222333000181", "12.ABC.345/01DE-35", "12ABC34501DE35"]
)
def test_cnpj_valid(value):
    assert Cnpj.is_valid(value)


@pytest.mark.parametrize(
    "value",
    [
        "11.222.333/0001-82",
        "00.000.000/0000-00",
        "1122233300018",
        "12.ABC.345/01DE-36",
        "12.ABC.345/01DE-3A",
        "1@.ABC.345/01DE-35",
        "11.222.333.0001-81",
    ],
)
def test_cnpj_invalid(value):
    assert not Cnpj.is_valid(value)


def test_cnpj_lowercase_normalised():
    assert Cnpj.parse("12.abc.345/01de-35").value == "12ABC34501DE35"


def test_cnh_reference_algorithm():
    assert Cnh.is_valid("90999039729")
    assert not Cnh.is_valid("90999039728")
    assert not Cnh.is_valid("11111111111")


def test_cnh_rejects_punctuation():
    assert not Cnh.is_valid("909.990.397-29")


def test_cnh_flipped_digit_is_invalid():
    rng = random.Random(7)
    checked = 0
    while checked < 100:
        base = "".join(str(rng.randrange(10)) for _ in range(11))
        if Cnh.is_valid(base):
            flipped = base[:3] + str((int(base[3]) + 1) % 10) + base[4:]
            assert not Cnh.is_valid(flipped)
            checked += 1


@pytest.mark.parametrize(
    ("value", "ok"),
    [("ABC1D23", True), ("ABC-1234", True), ("ABC1234", True), ("AB1C234", False), ("ABCD123", False)],
)
def test_plates(value, ok):
    assert Plate.is_valid(value) is ok


def test_plate_normalised():
    assert Plate.parse("abc-1234").value == "ABC1234"


def test_outer_whitespace_ok():
    assert Cpf.parse(" 529.982.247-25\n").value == "52998224725"


def test_errors_do_not_echo_value():
    with pytest.raises(InvalidIdentifierError) as exc:
        Cpf.parse("529.982.247-24")
    assert "529" not in str(exc.value)
    assert str(exc.value) == "invalid CPF"


def test_direct_construction_validates():
    with pytest.raises(InvalidIdentifierError):
        Cpf("123")


def test_formatted():
    assert Cpf.parse("52998224725").formatted == "529.982.247-25"
    assert Cnpj.parse("11222333000181").formatted == "11.222.333/0001-81"
    assert str(Cpf.parse("52998224725")) == "529.982.247-25"


ARABIC_INDIC, FULL_WIDTH = 0x0660, 0xFF10


def lookalike(s: str, zero: int) -> str:
    """Same text with ASCII digits swapped for another script's digits (built by code point)."""
    return "".join(chr(zero + int(c)) if c.isascii() and c.isdigit() else c for c in s)


@pytest.mark.parametrize(
    ("vo", "value"),
    [
        (Cpf, lookalike("12345678909", ARABIC_INDIC)),
        (Cpf, lookalike("529.982.247-25", FULL_WIDTH)),
        (Cnh, lookalike("90999039729", FULL_WIDTH)),
        (Cnpj, lookalike("11.222.333/0001-81", FULL_WIDTH)),
        (Plate, "ABC" + lookalike("1234", FULL_WIDTH)),
    ],
)
def test_rejects_non_ascii_digits(vo, value):
    assert not vo.is_valid(value)


@pytest.mark.parametrize(
    ("value", "digits"),
    [
        (Cpf.parse("52998224725"), "52998224725"),
        (Cnpj.parse("11222333000181"), "11222333000181"),
        (Cnh.parse("90999039729"), "90999039729"),
        (Plate.parse("ABC1D23"), "ABC1D23"),
    ],
)
def test_repr_does_not_expose_the_value(value, digits):
    text = repr(value)
    assert digits not in text
    assert text.startswith(type(value).__name__ + "(")
