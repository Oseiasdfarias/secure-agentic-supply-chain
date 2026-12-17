"""Models through the LiteLLM proxy (P11, ADR 0021): one OpenAI-compatible endpoint for every model.

The orchestrator asks for an alias (``local-small``, ``local-large``, ``external``) chosen per question by the
data classification; the proxy maps aliases to providers, falls back between local models, and logs usage
per ``user`` (the caller's client id). The client still retries the proxy itself (ADR 0020)."""

from __future__ import annotations

import threading

from pydantic import SecretStr
from strands.models import Model
from strands.models.openai import OpenAIModel

from supplychain.orchestrator.adapters.resilient_model import ResilientModel
from supplychain.orchestrator.application.resilience import Backoff, Breakers


class LiteLLMModels:
    def __init__(  # noqa: PLR0913 - endpoint, credentials and the two resilience policies
        self,
        url: str,
        key: SecretStr,
        timeout: float,
        backoff: Backoff,
        breakers: Breakers,
        *,
        default_alias: str,
    ) -> None:
        self._client_args = {
            "base_url": url.rstrip("/"),
            "api_key": key.get_secret_value(),
            "timeout": timeout,
        }
        self._backoff, self._breakers = backoff, breakers
        self._default = default_alias
        self._cache: dict[tuple[str, str], Model] = {}
        self._lock = threading.Lock()

    def for_context(self, alias: str, actor: str) -> Model:
        """The model for one question: ``alias`` from routing ("" = default), ``actor`` billed for it."""
        alias = alias or self._default
        with self._lock:
            if (alias, actor) not in self._cache:
                inner = OpenAIModel(client_args=self._client_args, model_id=alias, params={"user": actor})
                self._cache[(alias, actor)] = ResilientModel(
                    (f"litellm:{alias}", inner), None, self._backoff, self._breakers
                )
            return self._cache[(alias, actor)]
