"""Duplicate-submit protection (scope 5): the same Idempotency-Key gives the same answer once.

A phone on a weak network can send a save twice. With the header `Idempotency-Key`, the second
request returns the saved answer of the first, and creates nothing.
"""

from collections.abc import Callable
from typing import Annotated

from fastapi import Header, HTTPException, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.modules.platform.auth import CurrentUser
from app.modules.platform.models import IdempotencyKey

IdempotencyHeader = Annotated[str | None, Header(alias="Idempotency-Key", max_length=64)]


def run_once(
    session: Session,
    user: CurrentUser,
    key: str | None,
    endpoint: str,
    status_code: int,
    create: Callable[[], BaseModel],
) -> BaseModel | JSONResponse:
    """Run `create` once for each (user, key). `create` must not commit; this function commits."""
    if key:
        saved = session.get(IdempotencyKey, (user.id, key))
        if saved is not None:
            if saved.endpoint != endpoint:
                raise BusinessRuleError("idempotency_key_reused", "This Idempotency-Key was used for another request")
            return JSONResponse(saved.response, status_code=saved.status_code, headers={"Idempotent-Replay": "true"})
    result = create()
    if key:
        session.add(
            IdempotencyKey(
                user_id=user.id,
                key=key,
                endpoint=endpoint,
                status_code=status_code,
                response=jsonable_encoder(result),
            )
        )
    try:
        session.commit()
    except IntegrityError as exc:  # the same key arrived twice at the same time
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "The same request is already in progress") from exc
    return result
