"""Approvals port on the tools-gateway's plain HTTP routes, with the signed-in person's token."""

from __future__ import annotations

import re
from http import HTTPStatus
from typing import Any

import httpx

from supplychain.bff.application.errors import (
    AlreadyDecidedError,
    ApprovalForbiddenError,
    ApprovalsUnavailableError,
    ArgumentsChangedError,
    NotFoundError,
)
from supplychain.security.auth.model import Credentials

_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")  # token_urlsafe ids: no slash or dot, so no path tricks


class HttpApprovals:
    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def pending(self, credentials: Credentials) -> list[dict[str, Any]]:
        body = self._call("GET", "/approvals", credentials)
        return list(body.get("approvals", []))

    def decide(self, credentials: Credentials, approval_id: str, decision: str) -> dict[str, Any]:
        if not _ID.fullmatch(approval_id):
            raise NotFoundError
        return self._call("POST", f"/approvals/{approval_id}", credentials, {"decision": decision})

    def _call(
        self, method: str, path: str, credentials: Credentials, body: dict[str, str] | None = None
    ) -> dict[str, Any]:
        try:
            response = self._client.request(method, path, json=body, headers=credentials.as_header())
        except httpx.HTTPError as e:
            raise ApprovalsUnavailableError from e
        if response.status_code in {HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN}:
            raise ApprovalForbiddenError
        if response.status_code == HTTPStatus.NOT_FOUND:
            raise NotFoundError
        if response.status_code == HTTPStatus.CONFLICT:
            if _error(response) == "approved arguments changed":
                raise ArgumentsChangedError
            raise AlreadyDecidedError
        if response.status_code != HTTPStatus.OK:
            raise ApprovalsUnavailableError
        result: dict[str, Any] = response.json()
        return result


def _error(response: httpx.Response) -> str:
    """The gateway's ``error`` field; empty when a proxy answered with something that is not its JSON."""
    try:
        body = response.json()
    except ValueError:
        return ""
    return str(body.get("error", "")) if isinstance(body, dict) else ""
