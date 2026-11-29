"""Quality inspections of received lots."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from supplychain.domain.catalog import Sku
from supplychain.domain.errors import InvalidEntityError


class InspectionResult(StrEnum):
    PASS = "pass"  # noqa: S105 - inspection outcome, not a password
    FAIL = "fail"
    CONDITIONAL = "conditional"


@dataclass(frozen=True, slots=True)
class Inspection:
    id: str
    supplier_id: str
    sku: Sku
    result: InspectionResult
    defect_rate: float
    date: date

    def __post_init__(self) -> None:
        if not 0.0 <= self.defect_rate <= 1.0:
            raise InvalidEntityError("inspection", "defect rate must be between 0 and 1")
