"""Token verification port. Implementations: JWKS (Keycloak locally, Cognito on AWS) and test fakes."""

from typing import Protocol

from supplychain.security.auth.model import Principal


class TokenVerifier(Protocol):
    def verify(self, token: str) -> Principal:
        """Return the principal of a valid token, or raise InvalidTokenError."""
        ...
