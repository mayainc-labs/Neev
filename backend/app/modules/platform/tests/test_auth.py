"""Token verification tests with a local RSA key. No call to Clerk."""

import time
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.modules.platform.auth import ClerkTokenVerifier

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ISSUER = "https://clerk.example.test"


class FakeJWKS:
    def get_signing_key_from_jwt(self, token: str) -> Any:
        class K:
            key = KEY.public_key()

        return K()


def make_verifier() -> ClerkTokenVerifier:
    return ClerkTokenVerifier("", ISSUER, ["http://localhost:3000"], jwks_client=FakeJWKS())  # type: ignore[arg-type]


def token(**overrides: Any) -> str:
    claims = {
        "sub": "user_123",
        "iss": ISSUER,
        "azp": "http://localhost:3000",
        "exp": int(time.time()) + 60,
    } | overrides
    return jwt.encode(claims, KEY, algorithm="RS256")


def test_valid_token() -> None:
    assert make_verifier().verify(token())["sub"] == "user_123"


def test_expired_token_is_refused() -> None:
    with pytest.raises(jwt.ExpiredSignatureError):
        make_verifier().verify(token(exp=int(time.time()) - 60))


def test_wrong_party_is_refused() -> None:
    with pytest.raises(jwt.InvalidTokenError):
        make_verifier().verify(token(azp="https://evil.example"))


def test_wrong_issuer_is_refused() -> None:
    with pytest.raises(jwt.InvalidIssuerError):
        make_verifier().verify(token(iss="https://other.example"))
