"""Routes of the administrator: the operators' accounts. A temporary password is answered once."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from typing import Any

from fastapi import Cookie, FastAPI, HTTPException
from fastapi import Path as PathParam
from pydantic import BaseModel, Field

from supplychain.bff.application.errors import (
    AdminsOnlyError,
    DirectoryUnavailableError,
    InvalidPersonError,
    NotFoundError,
    OwnAccountError,
    UsernameTakenError,
)
from supplychain.bff.application.model import Persona, Session
from supplychain.bff.application.people import ManagePeople
from supplychain.bff.application.ports import Person

PERSON_ID = r"^[A-Za-z0-9-]{1,64}$"


class NewPerson(BaseModel):
    username: str = Field(max_length=64)
    first_name: str = Field(max_length=100)
    last_name: str = Field(max_length=100)
    role: Persona


class PersonChange(BaseModel):
    role: Persona | None = None
    enabled: bool | None = None


def add_administration(
    api: FastAPI, manage: ManagePeople, signed_in: Callable[[str | None], Session]
) -> None:
    @contextmanager
    def errors() -> Iterator[None]:
        try:
            yield
        except AdminsOnlyError as e:
            raise HTTPException(403, str(e)) from e
        except NotFoundError as e:
            raise HTTPException(404, "not found") from e
        except (UsernameTakenError, OwnAccountError) as e:
            raise HTTPException(409, str(e)) from e
        except InvalidPersonError as e:
            raise HTTPException(422, str(e)) from e
        except DirectoryUnavailableError as e:
            raise HTTPException(503, "identity provider unavailable") from e

    chosen = PathParam(pattern=PERSON_ID)

    @api.get("/api/people")
    def everyone(sid: str | None = Cookie(default=None)) -> dict[str, Any]:
        session = signed_in(sid)
        with errors():
            return {"people": [_person(p) for p in manage.everyone(session)]}

    @api.post("/api/people", status_code=201)
    def create(body: NewPerson, sid: str | None = Cookie(default=None)) -> dict[str, Any]:
        session = signed_in(sid)
        with errors():
            person, password = manage.create(
                session, body.username, body.first_name, body.last_name, body.role
            )
        return {"person": _person(person), "temporary_password": password}

    @api.post("/api/people/{person_id}")
    def change(
        body: PersonChange, person_id: str = chosen, sid: str | None = Cookie(default=None)
    ) -> dict[str, Any]:
        session = signed_in(sid)
        with errors():
            return {"person": _person(manage.change(session, person_id, body.role, body.enabled))}

    @api.post("/api/people/{person_id}/password")
    def reset_password(person_id: str = chosen, sid: str | None = Cookie(default=None)) -> dict[str, str]:
        session = signed_in(sid)
        with errors():
            return {"temporary_password": manage.reset_password(session, person_id)}


def _person(person: Person) -> dict[str, Any]:
    return asdict(person)
