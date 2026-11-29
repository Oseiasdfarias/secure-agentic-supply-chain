import random

import pytest

from security.pii import br_ids as b


@pytest.mark.parametrize("value", ["529.982.247-25", "52998224725"])
def test_cpf_accepts_both_formats(value):
    assert b.is_valid_cpf(value)


@pytest.mark.parametrize("value", ["529.982.247-24", "111.111.111-11", "00000000000", "5299822472", "529982247251"])
def test_cpf_rejects_invalid(value):
    assert not b.is_valid_cpf(value)


def test_cpf_rejects_repeated_digits():
    assert not b.is_valid_cpf("111.111.111-11")


@pytest.mark.parametrize("value", ["11.222.333/0001-81", "11222333000181"])
def test_cnpj_valid(value):
    assert b.is_valid_cnpj(value)


@pytest.mark.parametrize("value", ["11.222.333/0001-82", "00.000.000/0000-00", "1122233300018"])
def test_cnpj_invalid(value):
    assert not b.is_valid_cnpj(value)


def test_generated_cnh_are_valid_and_a_flipped_digit_is_not():
    rng = random.Random(7)
    for _ in range(200):
        cnh = b.make_cnh(rng)
        assert len(cnh) == 11 and cnh.isdigit() and b.is_valid_cnh(cnh)
        flipped = cnh[:3] + str((int(cnh[3]) + 1) % 10) + cnh[4:]
        assert not b.is_valid_cnh(flipped)


def test_cnh_rejects_repeated_digits():
    assert not b.is_valid_cnh("11111111111")


@pytest.mark.parametrize("value,ok", [("ABC1D23", True), ("ABC-1234", True), ("ABC1234", True), ("AB1C234", False), ("ABCD123", False)])
def test_plates(value, ok):
    assert b.is_valid_plate(value) is ok


def test_generated_plates_are_valid():
    rng = random.Random(3)
    assert all(b.is_valid_plate(b.make_plate(rng, mercosul=m)) for m in (True, False) for _ in range(50))


def test_formatting():
    assert b.format_cpf("52998224725") == "529.982.247-25"
    assert b.format_cnpj("11222333000181") == "11.222.333/0001-81"


@pytest.mark.parametrize("value", ["12.ABC.345/01DE-35", "12ABC34501DE35", "12.abc.345/01de-35"])
def test_cnpj_accepts_alphanumeric_format(value):
    assert b.is_valid_cnpj(value)


@pytest.mark.parametrize("value", ["12.ABC.345/01DE-36", "12.ABC.345/01DE-3A", "1@.ABC.345/01DE-35"])
def test_cnpj_rejects_invalid_alphanumeric(value):
    assert not b.is_valid_cnpj(value)
