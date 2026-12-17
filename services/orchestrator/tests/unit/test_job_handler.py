"""P12: what the worker does with one job: verify the token, answer with the job id as idempotency key."""

import pytest
from orchestrator_fakes import FakeChatAgent, FakeTokenVerifier, answer_question

from supplychain.orchestrator.application.errors import AgentUnavailableError
from supplychain.orchestrator.application.jobs import Job
from supplychain.orchestrator.worker import make_handler


def job(prompt="Stock of SKU-0001?", token="analyst-token"):  # noqa: S107 - a fake token
    return Job("msg-7", "s1", {"prompt": prompt, "token": token, "session": "agent-session-0001"})


def test_a_job_is_answered_as_its_caller_with_the_job_id_as_key():
    agent = FakeChatAgent("12 units")
    result = make_handler(answer_question(agent), FakeTokenVerifier())(job())
    assert result["result"] == "12 units"
    assert isinstance(result["trace"], list)
    assert agent.credentials[-1].token == "analyst-token"
    assert agent.contexts[-1].request_key == "msg-7"


def test_an_invalid_or_expired_token_is_a_result_not_a_retry():
    agent = FakeChatAgent()
    result = make_handler(answer_question(agent), FakeTokenVerifier())(job(token="expired"))
    assert result == {"error": "sign in again"}
    assert agent.prompts == []


def test_a_refused_prompt_is_a_result():
    result = make_handler(answer_question(FakeChatAgent()), FakeTokenVerifier())(job(prompt="   "))
    assert result == {"error": "empty prompt"}


def test_an_unavailable_agent_raises_so_the_job_is_retried():
    agent = FakeChatAgent(error=RuntimeError("model down"))
    with pytest.raises(AgentUnavailableError):
        make_handler(answer_question(agent), FakeTokenVerifier())(job())
