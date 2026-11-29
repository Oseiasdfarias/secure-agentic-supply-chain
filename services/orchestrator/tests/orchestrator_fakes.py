from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.model import READ, WRITE, Credentials, Principal

PRINCIPALS = {
    "analyst-token": Principal("analyst-client", frozenset({READ})),
    "supervisor-token": Principal("supervisor-client", frozenset({READ, WRITE})),
    "no-scope-token": Principal("analyst-client", frozenset()),
}
ANALYST = PRINCIPALS["analyst-token"]
ANALYST_CREDS = Credentials("analyst-token")


class FakeTokenVerifier:
    def verify(self, token: str) -> Principal:
        if token not in PRINCIPALS:
            raise InvalidTokenError
        return PRINCIPALS[token]


class FakeChatAgent:
    """ChatAgent fake: records prompts and credentials, returns a canned answer or raises."""

    def __init__(self, answer: str = "ok", error: Exception | None = None) -> None:
        self.prompts: list[str] = []
        self.credentials: list[Credentials] = []
        self._answer = answer
        self._error = error

    def answer(self, prompt: str, credentials: Credentials) -> str:
        self.prompts.append(prompt)
        self.credentials.append(credentials)
        if self._error is not None:
            raise self._error
        return self._answer
