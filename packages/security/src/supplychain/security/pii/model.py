"""What personal data looks like to the system."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum


class PiiType(StrEnum):
    CPF = "CPF"
    CNPJ = "CNPJ"
    CNH = "CNH"
    PLATE = "PLATE"
    PHONE = "PHONE"
    EMAIL = "EMAIL"
    PERSON = "PERSON"
    ADDRESS = "ADDRESS"


# A pseudonym as it appears in text: <CPF_1>, <PERSON_3>…
TOKEN = re.compile(r"<(" + "|".join(t.value for t in PiiType) + r")_([0-9]+)>")


@dataclass(frozen=True, slots=True)
class Finding:
    """A span of ``text[start:end]`` detected as ``kind`` (the value itself is never stored here)."""

    kind: PiiType
    start: int
    end: int
    score: float

    @property
    def length(self) -> int:
        return self.end - self.start
