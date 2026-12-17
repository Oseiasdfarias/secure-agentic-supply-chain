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
        self.contexts: list = []
        self._answer = answer
        self._error = error

    def answer(self, prompt: str, credentials: Credentials, context=None) -> str:
        self.prompts.append(prompt)
        self.credentials.append(credentials)
        self.contexts.append(context)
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
    def epoch(self):
        raise SecurityLayerUnavailableError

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
    return AnswerQuestion(agent, pseudonymizer(vault), (inbound, outbound), max_chars=max_chars)


class FakeMemoryStore:
    """MemoryStore fake: plain lists, same contract as the SQLite adapter (no expiry)."""

    def __init__(self) -> None:
        self.events: list[tuple[str, str, object]] = []
        self.records: list = []

    def align_vault(self, epoch):
        self.epochs = [*getattr(self, "epochs", []), epoch]

    def create_event(self, actor_id, session_id, turns, trace=()):
        self.events += [(actor_id, session_id, t) for t in turns]

    def list_events(self, actor_id, session_id, max_results):
        mine = [t for a, s, t in self.events if (a, s) == (actor_id, session_id)]
        return mine[-max_results:] if max_results else []

    def save_records(self, records):
        for r in records:
            if all((k.namespace, k.content) != (r.namespace, r.content) for k in self.records):
                self.records.append(r)

    def purge_token(self, actor_id, token):
        before = len(self.events) + len(self.records)
        self.events = [(a, s, t) for a, s, t in self.events if not (a == actor_id and token in t.text)]
        prefix = f"supplychain/user/{actor_id}/"
        self.records = [
            r for r in self.records if not (r.namespace.startswith(prefix) and token in r.content)
        ]
        return before - len(self.events) - len(self.records)

    def retrieve_records(self, namespace, query, top_k):
        return [r for r in reversed(self.records) if r.namespace == namespace][:top_k]


class FakeExtractor:
    def __init__(self, items=(), error: Exception | None = None) -> None:
        self.items = list(items)
        self.error = error
        self.seen: list = []

    def extract(self, turns):
        self.seen.append(list(turns))
        if self.error is not None:
            raise self.error
        return list(self.items)


class FakeScheduler:
    def __init__(self) -> None:
        self.scheduled: list[tuple[str, str]] = []

    def schedule(self, actor_id, session_id):
        self.scheduled.append((actor_id, session_id))
