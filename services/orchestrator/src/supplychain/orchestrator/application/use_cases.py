"""AnswerQuestion: authorize, validate, pseudonymize the prompt, ask the agent, map failures safely."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from supplychain.orchestrator.application.errors import AgentUnavailableError, InvalidPromptError
from supplychain.orchestrator.application.ports import ChatAgent
from supplychain.security.auth.model import READ, Credentials, Principal
from supplychain.security.auth.policy import authorize
from supplychain.security.pii.service import Pseudonymizer

DEFAULT_MAX_CHARS = 4000


@dataclass(frozen=True, slots=True)
class Answer:
    text: str
    pii: Mapping[str, int] = field(default_factory=dict)  # personal data found in the prompt, by type


class AnswerQuestion:
    def __init__(
        self, agent: ChatAgent, pseudonymizer: Pseudonymizer, max_chars: int = DEFAULT_MAX_CHARS
    ) -> None:
        self._agent = agent
        self._pseudonymizer = pseudonymizer
        self._max_chars = max_chars

    def __call__(self, prompt: str, caller: Principal, credentials: Credentials) -> Answer:
        authorize(caller, READ)  # defence in depth: the inbound middleware checks it too
        text = prompt.strip()
        if not text:
            raise InvalidPromptError("empty prompt")
        if len(text) > self._max_chars:
            raise InvalidPromptError("prompt too long")
        # Personal data never reaches the model: it is replaced by the caller's pseudonyms first.
        # If the vault or the detector fails, SecurityLayerUnavailableError propagates: fail closed.
        redaction = self._pseudonymizer.pseudonymize(text, caller.client_id)
        try:
            reply = self._agent.answer(redaction.text, credentials)
        except Exception as e:  # any failure below (model, network, MCP) is reported the same way
            raise AgentUnavailableError("agent unavailable") from e
        return Answer(reply, {kind.value: n for kind, n in redaction.counts.items()})
