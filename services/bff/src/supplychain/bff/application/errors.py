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


class LoginFailedError(Exception):
    def __init__(self) -> None:
        super().__init__("sign-in failed")  # never why: state, code and token problems look the same


class LoginExpiredError(Exception):
    def __init__(self) -> None:
        super().__init__("sign in again")


class ApprovalForbiddenError(Exception):
    def __init__(self) -> None:
        super().__init__("forbidden: only a signed-in supervisor decides")


class AlreadyDecidedError(Exception):
    def __init__(self) -> None:
        super().__init__("already decided")


class ArgumentsChangedError(Exception):
    """The gateway refused a record whose approved arguments no longer match their hash (P15)."""

    def __init__(self) -> None:
        super().__init__("approved arguments changed")


class ApprovalsUnavailableError(Exception):
    def __init__(self) -> None:
        super().__init__("approvals unavailable")


class OperatorsOnlyError(Exception):
    def __init__(self) -> None:
        super().__init__("operators only")


class AdminsOnlyError(Exception):
    def __init__(self) -> None:
        super().__init__("administrators only")


class InvalidTitleError(Exception):
    def __init__(self) -> None:
        super().__init__("invalid title")


class UsernameTakenError(Exception):
    def __init__(self) -> None:
        super().__init__("this username is in use")


class InvalidPersonError(Exception):
    """The message says which field, never its value."""


class OwnAccountError(Exception):
    def __init__(self) -> None:
        super().__init__("another administrator must change your account")


class DirectoryUnavailableError(Exception):
    def __init__(self) -> None:
        super().__init__("identity provider unavailable")
