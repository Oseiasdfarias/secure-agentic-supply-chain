"""One canonical form per value, so a person keeps one token whatever way their data was written.

The vault keys a value by ``HMAC(kind|value)``. Without a canonical form, ``529.982.247-25``,
``52998224725`` and the same digits written full-width would be three different keys: three tokens for one
person, and an erasure request for "the CPF" would miss two of them.
"""

from __future__ import annotations

import re
import unicodedata

from supplychain.domain.identifiers import Cpf
from supplychain.security.pii.model import PiiType

_NOT_DIGIT = re.compile(r"[^0-9]")


def canonical(kind: PiiType, value: str) -> str:
    """The form stored and looked up in the vault. A CPF becomes ``000.000.000-00`` when it is valid;
    other types (and anything that doesn't validate) are only trimmed."""
    if kind is PiiType.CPF:
        digits = _NOT_DIGIT.sub("", unicodedata.normalize("NFKC", value))
        if Cpf.is_valid(digits):
            return Cpf.parse(digits).formatted
    return value.strip()
