"""Brazilian identifiers as value objects: valid by construction, immutable, normalised.

Only ASCII digits are accepted (``[0-9]``, never ``\\d``, which matches any Unicode digit), and
``repr`` masks the value so it never leaks into tracebacks or logs.

These classes validate a value that is *meant* to be an identifier. Finding identifiers inside free
text is the job of the PII detectors (security package), which then confirm candidates with
``X.is_valid``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import ClassVar, Self

from supplychain.domain.errors import InvalidIdentifierError

_MOD11_SMALL_REMAINDER = 2  # mod-11 remainders below this give check digit 0
_CNH_MAX_DIGIT = 9  # a CNH check-digit sum above 9 wraps to 0


def _mod11(chars: str, weights: list[int]) -> int:
    """Check digit used by CPF and CNPJ. A character is worth ``ord(c) - 48`` (digits keep their value)."""
    rest = sum((ord(c) - 48) * w for c, w in zip(chars, weights, strict=True)) % 11
    return 0 if rest < _MOD11_SMALL_REMAINDER else 11 - rest


@dataclass(frozen=True, slots=True, repr=False)
class Identifier:
    """Base value object for codes: parse / is_valid / validation on construction (template method).

    Subclasses provide ``KIND``, ``_normalise`` (accepted textual forms) and ``_valid_normalised``.
    """

    value: str
    KIND: ClassVar[str] = "identifier"

    def __post_init__(self) -> None:
        if not self._valid_normalised(self.value):
            raise InvalidIdentifierError(self.KIND)

    @classmethod
    def parse(cls, s: str) -> Self:
        normalised = cls._normalise(s.strip())
        if normalised is None:
            raise InvalidIdentifierError(cls.KIND)
        return cls(normalised)

    @classmethod
    def is_valid(cls, s: str) -> bool:
        try:
            cls.parse(s)
        except InvalidIdentifierError:
            return False
        return True

    @classmethod
    def _normalise(cls, s: str) -> str | None:
        """Accepted textual form → normalised value, or None if the format is not accepted."""
        raise NotImplementedError

    @classmethod
    def _valid_normalised(cls, value: str) -> bool:
        """Check digits and structural rules on the normalised value."""
        raise NotImplementedError

    def __str__(self) -> str:
        return self.value

    def __repr__(self) -> str:
        # Never show the value: reprs end up in tracebacks, debuggers and logs.
        return f"{type(self).__name__}(***{self.value[-2:]})"


@dataclass(frozen=True, slots=True, repr=False)
class Cpf(Identifier):
    """Cadastro de Pessoas Físicas: ``000.000.000-00`` or 11 digits."""

    KIND: ClassVar[str] = "CPF"
    _FORMATS: ClassVar[re.Pattern[str]] = re.compile(r"[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|[0-9]{11}")

    @classmethod
    def _normalise(cls, s: str) -> str | None:
        return s.replace(".", "").replace("-", "") if cls._FORMATS.fullmatch(s) else None

    @classmethod
    def _valid_normalised(cls, value: str) -> bool:
        if not re.fullmatch(r"[0-9]{11}", value) or value == value[0] * 11:
            return False
        dv1 = _mod11(value[:9], list(range(10, 1, -1)))
        dv2 = _mod11(value[:9] + str(dv1), list(range(11, 1, -1)))
        return value[9:] == f"{dv1}{dv2}"

    @property
    def formatted(self) -> str:
        v = self.value
        return f"{v[:3]}.{v[3:6]}.{v[6:9]}-{v[9:]}"

    def __str__(self) -> str:
        return self.formatted


@dataclass(frozen=True, slots=True, repr=False)
class Cnpj(Identifier):
    """Cadastro Nacional da Pessoa Jurídica, numeric or alphanumeric (from July 2026).

    ``XX.XXX.XXX/XXXX-00`` or 14 characters; the first 12 are ``[0-9A-Z]``, the last 2 are digits.
    """

    KIND: ClassVar[str] = "CNPJ"
    _FORMATS: ClassVar[re.Pattern[str]] = re.compile(
        r"[0-9A-Z]{2}\.[0-9A-Z]{3}\.[0-9A-Z]{3}/[0-9A-Z]{4}-[0-9]{2}|[0-9A-Z]{12}[0-9]{2}"
    )
    _W1: ClassVar[list[int]] = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]

    @classmethod
    def _normalise(cls, s: str) -> str | None:
        upper = s.upper()
        if not cls._FORMATS.fullmatch(upper):
            return None
        return upper.replace(".", "").replace("/", "").replace("-", "")

    @classmethod
    def _valid_normalised(cls, value: str) -> bool:
        if not re.fullmatch(r"[0-9A-Z]{12}[0-9]{2}", value) or value == value[0] * 14:
            return False
        dv1 = _mod11(value[:12], cls._W1)
        dv2 = _mod11(value[:12] + str(dv1), [6, *cls._W1])
        return value[12:] == f"{dv1}{dv2}"

    @property
    def formatted(self) -> str:
        v = self.value
        return f"{v[:2]}.{v[2:5]}.{v[5:8]}/{v[8:12]}-{v[12:]}"

    def __str__(self) -> str:
        return self.formatted


def cnh_check_digits(base: str) -> tuple[int, int] | None:
    """Check digits of a 9-digit CNH base (reference algorithm), or None if the base has none."""
    v = sum(int(c) * w for c, w in zip(base, range(9, 0, -1), strict=True))
    dv1, discount = v % 11, 0
    if dv1 > _CNH_MAX_DIGIT:
        dv1, discount = 0, 2
    x = sum(int(c) * w for c, w in zip(base, range(1, 10), strict=True)) % 11
    dv2 = 0 if x > _CNH_MAX_DIGIT else x - discount
    return None if dv2 < 0 else (dv1, dv2)


@dataclass(frozen=True, slots=True, repr=False)
class Cnh(Identifier):
    """Carteira Nacional de Habilitação: exactly 11 digits, no punctuation."""

    KIND: ClassVar[str] = "CNH"

    @classmethod
    def _normalise(cls, s: str) -> str | None:
        return s if re.fullmatch(r"[0-9]{11}", s) else None

    @classmethod
    def _valid_normalised(cls, value: str) -> bool:
        if not re.fullmatch(r"[0-9]{11}", value) or value == value[0] * 11:
            return False
        dvs = cnh_check_digits(value[:9])
        return dvs is not None and value[9:] == f"{dvs[0]}{dvs[1]}"


@dataclass(frozen=True, slots=True, repr=False)
class Plate(Identifier):
    """Vehicle plate: old ``ABC-1234`` / ``ABC1234`` or Mercosul ``ABC1D23`` (case-insensitive)."""

    KIND: ClassVar[str] = "plate"
    _FORMATS: ClassVar[re.Pattern[str]] = re.compile(r"[A-Z]{3}-?[0-9]{4}|[A-Z]{3}[0-9][A-Z][0-9]{2}")

    @classmethod
    def _normalise(cls, s: str) -> str | None:
        upper = s.upper()
        return upper.replace("-", "") if cls._FORMATS.fullmatch(upper) else None

    @classmethod
    def _valid_normalised(cls, value: str) -> bool:
        return bool(re.fullmatch(r"[A-Z]{3}[0-9]{4}|[A-Z]{3}[0-9][A-Z][0-9]{2}", value))
