"""Domain errors. Messages never contain the offending value (it may be personal data)."""


class DomainError(Exception):
    """Base class for every domain rule violation."""


class InvalidIdentifierError(DomainError):
    """An identifier failed format or check-digit validation."""

    def __init__(self, kind: str) -> None:
        super().__init__(f"invalid {kind}")
        self.kind = kind
