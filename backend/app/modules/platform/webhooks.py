"""Clerk webhook: keep plat_users synchronised with Clerk users.

The signature is verified before the payload is used. Users are never deleted: they are disabled.
"""

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from svix.webhooks import Webhook, WebhookVerificationError

from app.core.config import get_settings
from app.core.db import get_session
from app.modules.platform import audit
from app.modules.platform.models import User
from app.modules.platform.organizations import ensure_membership, only_org_id, organisation_count

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def _primary_email(data: dict[str, Any]) -> str:
    primary_id = data.get("primary_email_address_id")
    for item in data.get("email_addresses", []):
        if item.get("id") == primary_id:
            return str(item.get("email_address", ""))
    return ""


@router.post("/clerk", status_code=status.HTTP_204_NO_CONTENT)
async def clerk_webhook(request: Request, session: Annotated[Session, Depends(get_session)]) -> None:
    secret = get_settings().clerk_webhook_signing_secret
    if not secret:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Webhook secret is not set")
    body = await request.body()
    try:
        Webhook(secret).verify(body, dict(request.headers))
    except WebhookVerificationError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid signature") from exc
    event: dict[str, Any] = json.loads(body)

    kind = event.get("type")
    data: dict[str, Any] = event.get("data", {})
    clerk_id = str(data.get("id", ""))
    if not clerk_id:
        return
    user = session.scalar(select(User).where(User.clerk_user_id == clerk_id))
    before = audit.snapshot(user) if user else None

    if kind in {"user.created", "user.updated"}:
        name = " ".join(p for p in (data.get("first_name"), data.get("last_name")) if p)
        new = user is None
        if user is None:
            # A new person can sign in, but sees no organisation until a membership gives access.
            user = User(clerk_user_id=clerk_id, status="active")
            session.add(user)
        user.email = _primary_email(data)
        user.full_name = name
        if data.get("banned"):
            user.status = "disabled"
        if new and organisation_count(session) == 1:
            # Until invitations exist (phase 2): with one organisation, a new person gets a disabled
            # membership in it, and an administrator activates it, as before multi-tenancy.
            session.flush()
            ensure_membership(session, only_org_id(session), user.id)
    elif kind == "user.deleted" and user is not None:
        user.status = "disabled"
    if user is not None:
        session.flush()
        after = audit.snapshot(user)
        if after != before:
            audit.record(session, "clerk_webhook", f"clerk.{kind}", "user", user.id, before=before, after=after)
    session.commit()
