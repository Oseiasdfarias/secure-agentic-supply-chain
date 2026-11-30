class AgentUnavailableError(Exception):
    def __init__(self) -> None:
        super().__init__("agent unavailable")


class RevealForbiddenError(Exception):
    def __init__(self) -> None:
        super().__init__("forbidden: revealing a value requires supplychain/write")


class NotFoundError(Exception):
    def __init__(self) -> None:
        super().__init__("not found")


class IdentityUnavailableError(Exception):
    def __init__(self) -> None:
        super().__init__("identity provider unavailable")


class ErasureForbiddenError(Exception):
    def __init__(self) -> None:
        super().__init__("forbidden: erasing personal data requires supplychain/write")


class InvalidCpfError(Exception):
    def __init__(self) -> None:
        super().__init__("invalid CPF")  # never the value
