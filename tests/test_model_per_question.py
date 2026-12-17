"""P11 across services: the agent asks its model source for the alias routing chose, for the caller."""

from gateway_server import DATA, FakeTokenVerifier, passthrough_pseudonymizer, running
from test_resilience_gateway import Answers

from supplychain.orchestrator.adapters.strands_agent import StrandsChatAgent
from supplychain.orchestrator.application.memory import AgentContext
from supplychain.security.auth.model import Credentials
from supplychain.tools_gateway.main import Settings, build


class Source:
    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []

    def for_context(self, alias: str, actor: str):
        self.asked.append((alias, actor))
        return Answers()


def test_each_question_gets_the_model_for_its_route_and_caller():
    gateway = build(
        Settings(data_dir=DATA), verifier=FakeTokenVerifier(), pseudonymizer=passthrough_pseudonymizer()
    )
    source = Source()
    with running(gateway.app) as url:
        agent = StrandsChatAgent(source, f"{url}/mcp")
        context = AgentContext(model_alias="local-small", actor="analyst-client")
        assert agent.answer("hi", Credentials("analyst-token"), context) == "fine"
    assert source.asked == [("local-small", "analyst-client")]
