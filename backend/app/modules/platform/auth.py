"""Clerk token verification and the current-user dependency.

Clerk answers "who is this user?". The ERP database answers "what can this user do?".
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any, Protocol

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session
from app.core.tenancy import set_org
from app.modules.platform.models import Membership, Organization, User

bearer = HTTPBearer(auto_error=False)


class TokenVerifier(Protocol):
    def verify(self, token: str) -> dict[str, Any]: ...


class ClerkTokenVerifier:
    """Verify a Clerk session token: signature (JWKS), expiry, issuer, and authorised party."""

    def __init__(
        self,
        jwks_url: str,
        issuer: str,
        authorized_parties: list[str],
        jwks_client: jwt.PyJWKClient | None = None,
    ) -> None:
        self._jwks = jwks_client or jwt.PyJWKClient(jwks_url, cache_keys=True)
        self._issuer = issuer
        self._parties = authorized_parties

    def verify(self, token: str) -> dict[str, Any]:
        key = self._jwks.get_signing_key_from_jwt(token).key
        claims: dict[str, Any] = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            issuer=self._issuer or None,
            options={"require": ["exp", "sub"], "verify_aud": False},
            leeway=5,
        )
        azp = claims.get("azp")
        if azp and azp not in self._parties:
            raise jwt.InvalidTokenError("unauthorised party")
        return claims


class MissingConfigVerifier:
    """Used when Clerk is not configured. Every token is refused with HTTP 503."""

    def verify(self, token: str) -> dict[str, Any]:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Authentication is not configured")


@lru_cache
def get_token_verifier() -> TokenVerifier:
    s = get_settings()
    if not s.clerk_jwks_url:
        return MissingConfigVerifier()
    return ClerkTokenVerifier(s.clerk_jwks_url, s.clerk_issuer, s.authorized_party_list)


@dataclass(frozen=True)
class SignedInUser:
    """A person who is signed in. The organisation is not chosen yet."""

    id: int
    clerk_user_id: str
    email: str
    full_name: str


def is_platform_admin(user: SignedInUser) -> bool:
    return user.email.lower() in get_settings().platform_admins


@dataclass(frozen=True)
class CurrentUser(SignedInUser):
    """A signed-in user who works in one organisation, with an active membership."""

    org_id: int


def _unauthorised() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")


LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def dev_user_email(request: Request) -> str | None:
    """The local development sign-in (no Clerk). All these must be true, or it is off:

    - APP_ENV is "local", and DEV_AUTH_USER has one or more emails (create_app refuses other environments);
    - the request comes from this computer (loopback address);
    - the header X-Dev-User has one of these emails.
    """
    s = get_settings()
    if s.app_env != "local" or not s.dev_auth_user:
        return None
    host = request.client.host if request.client else ""
    if host not in LOOPBACK:
        return None
    email = request.headers.get("x-dev-user", "")
    return email.lower() if email and email.lower() in s.dev_auth_emails else None


def get_signed_in_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    verifier: Annotated[TokenVerifier, Depends(get_token_verifier)],
    session: Annotated[Session, Depends(get_session)],
) -> SignedInUser:
    """The signed-in person. Use it only for endpoints that are not in one organisation."""
    if credentials is None:
        email = dev_user_email(request)
        if email is None:
            raise _unauthorised()
        user = session.scalar(select(User).where(func.lower(User.email) == email))
        if user is None:
            # Local development has no Clerk webhook: the first request makes the person. The first page
            # sends several requests at the same time, so a second insert does nothing.
            session.execute(
                pg_insert(User)
                .values(clerk_user_id=f"dev_{email}", email=email, full_name=email.split("@")[0].title())
                .on_conflict_do_nothing()
            )
            session.commit()
            user = session.scalar(select(User).where(func.lower(User.email) == email))
    else:
        try:
            claims = verifier.verify(credentials.credentials)
        except jwt.PyJWTError as exc:
            raise _unauthorised() from exc
        user = session.scalar(select(User).where(User.clerk_user_id == claims["sub"]))
    if user is None or user.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User is not active in the ERP")
    return SignedInUser(user.id, user.clerk_user_id, user.email, user.full_name)


def active_org_ids(session: Session, user_id: int) -> list[int]:
    """The organisations where the user has an active membership, and the organisation is active."""
    return list(
        session.scalars(
            select(Membership.org_id)
            .join(Organization, Organization.id == Membership.org_id)
            .where(Membership.user_id == user_id, Membership.status == "active", Organization.status == "active")
            .order_by(Membership.org_id)
        )
    )


def get_current_user(
    signed_in: Annotated[SignedInUser, Depends(get_signed_in_user)],
    session: Annotated[Session, Depends(get_session)],
    x_org_id: Annotated[int | None, Header()] = None,
) -> CurrentUser:
    """The signed-in user in the organisation of the request (header X-Org-Id).

    Without the header, the user's only organisation is used. The membership is checked on each
    request: the header alone never gives access. The organisation is then put on the session.
    """
    org_ids = active_org_ids(session, signed_in.id)
    if x_org_id is not None:
        if x_org_id not in org_ids:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You have no access to this organisation")
        org_id = x_org_id
    elif len(org_ids) == 1:
        org_id = org_ids[0]
    elif not org_ids:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not an active member of an organisation")
    else:
        raise HTTPException(status.HTTP_409_CONFLICT, "Choose an organisation (header X-Org-Id)")
    set_org(session, org_id)
    return CurrentUser(signed_in.id, signed_in.clerk_user_id, signed_in.email, signed_in.full_name, org_id)
