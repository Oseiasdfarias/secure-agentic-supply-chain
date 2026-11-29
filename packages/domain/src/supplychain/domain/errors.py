"""Domain errors. Messages never contain the offending value (it may be personal data)."""


class DomainError(Exception):
    """Base class for every domain rule violation."""


class InvalidIdentifierError(DomainError):
    """An identifier failed format or check-digit validation."""

    def __init__(self, kind: str) -> None:
        super().__init__(f"invalid {kind}")
        self.kind = kind


class InvalidEntityError(DomainError):
    """An entity invariant was violated. ``reason`` describes the rule, never the value."""

    def __init__(self, entity: str, reason: str) -> None:
        super().__init__(f"invalid {entity}: {reason}")
        self.entity = entity
        self.reason = reason
