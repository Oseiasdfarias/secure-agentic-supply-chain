import base64
import json

import httpx

from supplychain.evals.langfuse import LangfuseScores
from supplychain.evals.model import CaseResult


def test_eval_scores_are_posted_with_the_case_trace_id() -> None:
    posted: list[tuple[str, dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        posted.append((request.headers["authorization"], json.loads(request.content)))
        return httpx.Response(200, json={"id": "s1"})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://langfuse")
    scores = LangfuseScores(client, "pk-lf-1", "sk-lf-2")
    case = CaseResult(
        "ag-14", False, "privacy", {"checks": {"tools": True, "privacy": True, "answer": False}}
    )
    scores.post_case("0af7651916cd43dd8448eb211c80319c", case)
    auth = "Basic " + base64.b64encode(b"pk-lf-1:sk-lf-2").decode()
    assert {a for a, _ in posted} == {auth}
    bodies = {b["name"]: b for _, b in posted}
    assert bodies["task_success"]["value"] == 0
    assert bodies["answer"]["value"] == 0
    assert bodies["privacy"]["value"] == 1
    assert all(b["traceId"] == "0af7651916cd43dd8448eb211c80319c" for b in bodies.values())
    assert bodies["task_success"]["comment"] == "ag-14 (privacy)"


def test_a_langfuse_failure_never_fails_the_eval() -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    scores = LangfuseScores(httpx.Client(transport=httpx.MockTransport(down), base_url="http://x"), "p", "s")
    scores.post_case("0" * 32, CaseResult("ag-1", True, "lookup", {"checks": {}}))
    assert scores.failures == 1
