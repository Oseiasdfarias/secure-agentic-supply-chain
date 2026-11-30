from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.model import READ, WRITE, Credentials, Principal
from supplychain.security.pii.model import PiiType
from supplychain.security.pii.vaults import InMemoryVault

PRINCIPALS = {
    "analyst-token": Principal("analyst-client", frozenset({READ})),
    "supervisor-token": Principal("supervisor-client", frozenset({READ, WRITE})),
}


class FakeTokens:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def credentials(self, persona):
        self.asked.append(persona.value)
        return Credentials(f"{persona.value}-token")


class FakeVerifier:
    def verify(self, token):
        if token not in PRINCIPALS:
            raise InvalidTokenError
        return PRINCIPALS[token]


class FakeOrchestrator:
    def __init__(self, reply=None, error=None) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.reply = reply or {
            "result": "Pedido de <PERSON_1>",
            "trace": [{"layer": "pii", "action": "pseudonymized", "detail": "PERSON x1"}],
        }
        self.error = error

    def ask(self, prompt, credentials, session_id):
        self.calls.append((prompt, credentials.token, session_id))
        if self.error:
            raise self.error
        return self.reply


def vault_with(actor="supervisor-client", value="Júlia Vieira"):
    vault = InMemoryVault()
    token = vault.tokenize(actor, PiiType.PERSON, value)
    return vault, token
