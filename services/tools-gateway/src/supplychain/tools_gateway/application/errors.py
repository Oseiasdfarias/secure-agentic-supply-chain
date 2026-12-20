"""Errors a tool can report back to the agent. Messages never contain personal data."""


class ToolError(Exception):
    """Base class: the message is safe to return to the caller."""


class NotFoundError(ToolError):
    def __init__(self, kind: str) -> None:
        super().__init__(f"{kind} not found")


class InvalidInputError(ToolError):
    pass


class AlreadyDecidedError(ToolError):
    def __init__(self) -> None:
        super().__init__("already decided")


class IntegrityError(ToolError):
    """The stored arguments no longer match the hash taken when the approval was requested."""

    def __init__(self) -> None:
        super().__init__("approved arguments changed")
