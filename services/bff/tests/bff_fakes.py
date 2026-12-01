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
    def __init__(self, reply=None, error=None, purge_error=None, purge_count=2) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.purges: list[tuple[str, str, str]] = []
        self.purge_error, self.purge_count = purge_error, purge_count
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

    def purge_memory(self, credentials, actor, token, session_id):
        self.purges.append((credentials.token, actor, token))
        if self.purge_error:
            raise self.purge_error
        return self.purge_count


def vault_with(actor="supervisor-client", value="Júlia Vieira"):
    vault = InMemoryVault()
    token = vault.tokenize(actor, PiiType.PERSON, value)
    return vault, token
