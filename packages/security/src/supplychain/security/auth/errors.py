"""Auth errors. Messages never contain the token or claims."""


class AuthError(Exception):
    """Base class for authentication and authorization failures."""


class InvalidTokenError(AuthError):
    def __init__(self) -> None:
        super().__init__("invalid token")


class ForbiddenError(AuthError):
    def __init__(self, scope: str) -> None:
        super().__init__(f"forbidden: requires {scope}")
        self.scope = scope
