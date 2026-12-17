"""P12 across services: the same question delivered twice (a queue's at-least-once) creates one request.

The orchestrator's agent talks to the real gateway over MCP; a scripted model asks for the same reorder on
every run, the way a re-executed question would."""

import json

from gateway_server import DATA, FakeTokenVerifier, passthrough_pseudonymizer, running
from strands.models import Model

from supplychain.orchestrator.adapters.strands_agent import StrandsChatAgent
from supplychain.orchestrator.application.memory import AgentContext
from supplychain.security.auth.model import Credentials
from supplychain.tools_gateway.main import Settings, build


class ReorderOnceModel(Model):
    """Turn 1: ask for the reorder. Turn 2: answer. Restarts for every run (each run is a fresh agent)."""

    def __init__(self) -> None:
        self.turns = 0
        self.replies: list[dict] = []

    def update_config(self, **_: object) -> None: ...

    def get_config(self) -> dict[str, object]:
        return {}

    def structured_output(self, *args: object, **kwargs: object) -> object:
        raise NotImplementedError

    async def stream(self, messages, *args, **kwargs):  # type: ignore[override]
        last = messages[-1]["content"][0]
        yield {"messageStart": {"role": "assistant"}}
        if "toolResult" not in last:
            tool = {"toolUseId": f"t{self.turns}", "name": "inventory___request_reorder"}
            yield {"contentBlockStart": {"start": {"toolUse": tool}}}
            args = json.dumps({"sku": "SKU-0013", "qty": 40})
            yield {"contentBlockDelta": {"delta": {"toolUse": {"input": args}}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "tool_use"}}
        else:
            self.replies.append(json.loads(last["toolResult"]["content"][0]["text"]))
            yield {"contentBlockDelta": {"delta": {"text": "Requested; it awaits approval."}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "end_turn"}}
        self.turns += 1
        yield {"metadata": {"usage": {"inputTokens": 5, "outputTokens": 5, "totalTokens": 10}, "metrics": {}}}


def run_twice(first_key: str, second_key: str):
    model = ReorderOnceModel()
    gateway = build(
        Settings(data_dir=DATA), verifier=FakeTokenVerifier(), pseudonymizer=passthrough_pseudonymizer()
    )
    with running(gateway.app) as url:
        agent = StrandsChatAgent(model, f"{url}/mcp")
        for key in (first_key, second_key):
            context = AgentContext(request_key=key)
            agent.answer("Reorder 40 of SKU-0013.", Credentials("supervisor-token"), context)
    return gateway, model.replies


def test_a_redelivered_question_creates_one_request():
    gateway, replies = run_twice("msg-1", "msg-1")
    assert len(gateway.approvals.pending()) == 1
    assert replies[0]["approval_id"] == replies[1]["approval_id"]
    assert replies[1]["replayed"] is True


def test_two_different_questions_create_two_requests():
    gateway, _ = run_twice("msg-1", "msg-2")
    assert len(gateway.approvals.pending()) == 2
