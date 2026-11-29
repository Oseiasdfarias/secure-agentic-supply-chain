"""Authorization policy: a principal may do something only if it holds the required scope."""

from supplychain.security.auth.errors import ForbiddenError
from supplychain.security.auth.model import Principal


def authorize(principal: Principal, scope: str) -> None:
    if not principal.has(scope):
        raise ForbiddenError(scope)
