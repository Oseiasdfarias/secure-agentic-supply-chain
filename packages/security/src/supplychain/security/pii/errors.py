"""PII errors. Messages name the type, never the value."""


class PiiError(Exception):
    pass


class PiiBlockedError(PiiError):
    def __init__(self, kind: str) -> None:
        super().__init__(f"personal data of type {kind} is not allowed here")
        self.kind = kind


class SecurityLayerUnavailableError(PiiError):
    def __init__(self) -> None:
        super().__init__("security layer unavailable")
