"""The BFF waits for the orchestrator longer than any request may last."""

from supplychain.bff.main import Settings
from supplychain.security.budget import DEFAULT_MAX_SECONDS


def test_the_orchestrator_timeout_outlasts_the_request_budget(monkeypatch):
    monkeypatch.setenv("REQUEST_TIMEOUT", "120")  # the orchestrator's model-call timeout, in the shared .env
    s = Settings(_env_file=None)
    assert s.orchestrator_timeout > DEFAULT_MAX_SECONDS
