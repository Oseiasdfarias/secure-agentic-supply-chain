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
