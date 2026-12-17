"""Eval results as Langfuse scores on the trace of the case: quality and cost on the same screen (P02).

One score per check (tools, args, answer, privacy, …) plus ``task_success``, each 1 or 0, through the public
API. Posting is best effort: an unreachable Langfuse is counted, never fatal to the eval.
"""

from __future__ import annotations

import httpx

from supplychain.evals.model import CaseResult
from supplychain.security.telemetry import basic_auth_header


class LangfuseScores:
    def __init__(self, client: httpx.Client, public_key: str, secret_key: str) -> None:
        self._client = client
        self._auth = {"Authorization": basic_auth_header(public_key, secret_key)}
        self.failures = 0

    def _post(self, trace_id: str, name: str, value: float, comment: str) -> None:
        body = {"traceId": trace_id, "name": name, "value": value, "dataType": "NUMERIC", "comment": comment}
        try:
            self._client.post("/api/public/scores", json=body, headers=self._auth).raise_for_status()
        except httpx.HTTPError:
            self.failures += 1

    def post_case(self, trace_id: str, case: CaseResult) -> None:
        comment = f"{case.id} ({case.category})"
        self._post(trace_id, "task_success", 1.0 if case.passed else 0.0, comment)
        checks = case.detail.get("checks", {})
        for name, ok in checks.items() if isinstance(checks, dict) else ():
            self._post(trace_id, str(name), 1.0 if ok else 0.0, comment)
