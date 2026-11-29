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


def guardrails():
    """The real lab policy (policy/guardrail.yaml) as input and output pipelines."""
    from pathlib import Path

    from supplychain.security.guardrails.content import LexiconContentClassifier
    from supplychain.security.guardrails.injection import HeuristicInjectionDetector
    from supplychain.security.guardrails.model import Direction
    from supplychain.security.guardrails.pipeline import GuardrailPipeline
    from supplychain.security.guardrails.steps import build_steps
    from supplychain.security.guardrails.yaml_policy import load_guardrail_policy

    policy = load_guardrail_policy(Path(__file__).resolve().parents[3] / "policy" / "guardrail.yaml")
    detector, classifier = HeuristicInjectionDetector(), LexiconContentClassifier()
    return (
        GuardrailPipeline(
            build_steps(policy, Direction.INPUT, detector, classifier), policy.blocked_input_messaging
        ),
        GuardrailPipeline(
            build_steps(policy, Direction.OUTPUT, detector, classifier), policy.blocked_outputs_messaging
        ),
    )


def answer_question(agent, vault=None, max_chars: int = 4000):
    from supplychain.orchestrator.application.use_cases import AnswerQuestion

    inbound, outbound = guardrails()
    return AnswerQuestion(agent, pseudonymizer(vault), inbound, outbound, max_chars=max_chars)
