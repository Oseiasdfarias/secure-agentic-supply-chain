"""The supervisor's decisions on writes the agent asked for (P04, ADR 0018). Human actions, never tools."""

from __future__ import annotations

import logging
from typing import Any

from supplychain.bff.application.errors import ApprovalForbiddenError
from supplychain.bff.application.login import Login
from supplychain.bff.application.model import Persona, Session
from supplychain.bff.application.ports import Approvals

audit = logging.getLogger("supplychain.audit")
DECISIONS = ("approve", "reject")


def _signed_in_supervisor(session: Session) -> None:
    """Checked here, before any call: the gateway checks the token's role and scope again."""
    if session.persona is not Persona.SUPERVISOR or not session.username:
        audit.warning("approval refused for %s", session.username or "a session without sign-in")
        raise ApprovalForbiddenError


class ListApprovals:
    def __init__(self, login: Login, approvals: Approvals) -> None:
        self._login = login
        self._approvals = approvals

    def __call__(self, session: Session) -> list[dict[str, Any]]:
        _signed_in_supervisor(session)
        return self._approvals.pending(self._login.credentials(session))


class DecideApproval:
    def __init__(self, login: Login, approvals: Approvals) -> None:
        self._login = login
        self._approvals = approvals

    def __call__(self, session: Session, approval_id: str, decision: str) -> dict[str, Any]:
        if decision not in DECISIONS:
            raise ValueError("decision must be 'approve' or 'reject'")
        _signed_in_supervisor(session)
        result = self._approvals.decide(self._login.credentials(session), approval_id, decision)
        audit.info("approval %s: %s by %s", approval_id, decision, session.username)
        return result
