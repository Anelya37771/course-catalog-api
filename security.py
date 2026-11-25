"""Passwords and tokens: no HTTP, only cryptography."""

from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from config import settings

ALGORITHM = "HS256"
ISSUER = "course-catalog-api"

password_hash = PasswordHash.recommended()  # Argon2id
# Hash of a "non-existent" password: verified when no user has this e-mail.
DUMMY_HASH = password_hash.hash("not-a-real-password")


def create_access_token(user_id: int, version: int) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user_id),  # RFC 7519: sub is a string
        "ver": version,  # the user's token version at the time of issue
        "iss": ISSUER,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(claims, settings.secret_key, algorithm=ALGORITHM)


def read_access_token(token: str) -> tuple[int, int]:
    """Returns (user id, token version) or raises jwt.InvalidTokenError."""
    claims = jwt.decode(
        token,
        settings.secret_key,
        algorithms=[ALGORITHM],  # the server names the algorithm, not the token
        issuer=ISSUER,
        options={"require": ["exp", "sub", "iss"]},  # no exp - no entry
    )
    try:
        return int(claims["sub"]), int(claims["ver"])
    except (KeyError, ValueError):
        # a token without ver (issued before the migration) is invalid like any other
        raise jwt.InvalidTokenError("sub or ver is not valid") from None
