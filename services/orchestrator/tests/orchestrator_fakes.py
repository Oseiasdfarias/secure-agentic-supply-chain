import re

from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.model import READ, WRITE, Credentials, Principal
from supplychain.security.pii.errors import SecurityLayerUnavailableError
from supplychain.security.pii.model import Finding, PiiType
from supplychain.security.pii.policy import DataPolicy
from supplychain.security.pii.service import Pseudonymizer
from supplychain.security.pii.vaults import InMemoryVault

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


class SimpleDetector:
    """Detects CPFs, one name and phones: enough for orchestrator tests (Presidio is tested elsewhere)."""

    PATTERNS = (
        (PiiType.CPF, r"\d{3}\.\d{3}\.\d{3}-\d{2}"),
        (PiiType.PERSON, r"Júlia Vieira"),
        (PiiType.PHONE, r"\(\d{2}\) \d{4,5}-\d{4}"),
    )

    def detect(self, text: str) -> list[Finding]:
        return [
            Finding(kind, m.start(), m.end(), 0.9) for kind, p in self.PATTERNS for m in re.finditer(p, text)
        ]


class DownVault:
    def tokenize(self, actor, kind, value):
        raise SecurityLayerUnavailableError

    def resolve(self, actor, token):
        raise SecurityLayerUnavailableError


def pseudonymizer(vault=None) -> Pseudonymizer:
    return Pseudonymizer(SimpleDetector(), vault or InMemoryVault(), DataPolicy())
