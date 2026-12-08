"""Clerk token verification and the current-user dependency.

Clerk answers "who is this user?". The ERP database answers "what can this user do?".
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any, Protocol

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session
from app.modules.platform.models import User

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
class CurrentUser:
    id: int
    clerk_user_id: str
    email: str
    full_name: str


def _unauthorised() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")


LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def dev_user_email(request: Request) -> str | None:
    """The local development sign-in (no Clerk). All these must be true, or it is off:

    - APP_ENV is "local", and DEV_AUTH_USER has an email (create_app refuses other environments);
    - the request comes from this computer (loopback address);
    - the header X-Dev-User has the same email.
    """
    s = get_settings()
    if s.app_env != "local" or not s.dev_auth_user:
        return None
    host = request.client.host if request.client else ""
    if host not in LOOPBACK:
        return None
    email = request.headers.get("x-dev-user", "")
    return email if email and email.lower() == s.dev_auth_user.lower() else None


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    verifier: Annotated[TokenVerifier, Depends(get_token_verifier)],
    session: Annotated[Session, Depends(get_session)],
) -> CurrentUser:
    if credentials is None:
        email = dev_user_email(request)
        if email is None:
            raise _unauthorised()
        dev = session.scalar(select(User).where(User.email == email, User.status == "active"))
        if dev is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "User is not active in the ERP")
        return CurrentUser(dev.id, dev.clerk_user_id, dev.email, dev.full_name)
    try:
        claims = verifier.verify(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise _unauthorised() from exc
    user = session.scalar(select(User).where(User.clerk_user_id == claims["sub"]))
    if user is None or user.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User is not active in the ERP")
    return CurrentUser(user.id, user.clerk_user_id, user.email, user.full_name)
