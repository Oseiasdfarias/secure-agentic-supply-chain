"""P11: the use case picks the model alias from the data classification and records why in the trace."""

from orchestrator_fakes import FakeChatAgent, FakeTokenVerifier, guardrails, pseudonymizer

from supplychain.orchestrator.application.use_cases import AnswerQuestion
from supplychain.security.auth.model import Credentials
from supplychain.security.guardrails.model import TraceEvent
from supplychain.security.pii.model import PiiType
from supplychain.security.routing import ModelRoutingPolicy

POLICY = ModelRoutingPolicy(frozenset(PiiType), "local-")


def ask(prompt: str, preferred: str = "external"):
    agent = FakeChatAgent("ok")
    use_case = AnswerQuestion(agent, pseudonymizer(), guardrails(), routing=(POLICY, preferred))
    caller = FakeTokenVerifier().verify("analyst-token")
    answer = use_case(prompt, caller, Credentials("analyst-token"))
    return agent.contexts[0], answer


def test_a_cpf_in_the_question_sends_it_to_a_local_model():
    context, answer = ask("Quais pedidos tem o cliente de CPF 529.982.247-25?")
    assert context.model_alias == "local-small"
    assert (
        TraceEvent("model_route", "rerouted", "external → local-small (confidential data: CPF)")
        in answer.trace
    )


def test_a_question_without_personal_data_keeps_the_preferred_model():
    context, answer = ask("How many units of SKU-0013 are in stock?")
    assert context.model_alias == "external"
    assert TraceEvent("model_route", "passed", "external") in answer.trace


def test_the_caller_is_passed_on_for_cost_attribution():
    context, _ = ask("How many units of SKU-0013?")
    assert context.actor == "analyst-client"


def test_without_a_routing_policy_nothing_is_chosen_or_traced():
    agent = FakeChatAgent("ok")
    use_case = AnswerQuestion(agent, pseudonymizer(), guardrails())
    caller = FakeTokenVerifier().verify("analyst-token")
    answer = use_case("hi", caller, Credentials("analyst-token"))
    assert agent.contexts[0].model_alias == ""
    assert all(e.layer != "model_route" for e in answer.trace)
