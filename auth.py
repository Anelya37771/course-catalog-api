"""Login and permission checks: FastAPI dependencies and the /auth/login route."""

from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import get_db
from models import User
from schemas import Token
from security import (
    DUMMY_HASH,
    create_access_token,
    password_hash,
    read_access_token,
)

SessionDep = Annotated[Session, Depends(get_db)]
# auto_error=False: without the header the scheme returns None instead of 401,
# the decision to let an anonymous request in is ours (GraphQL needs it).
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)
router = APIRouter(prefix="/auth", tags=["auth"])


def unauthorized(detail: str) -> HTTPException:
    # RFC 9110 §15.5.2: a 401 must carry WWW-Authenticate
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email))
    # A hash is verified in every outcome: the response time must not reveal
    # whether the e-mail is registered.
    hashed = user.password_hash if user else DUMMY_HASH
    # verify_and_update also returns a new hash if the stored one has outdated
    # parameters (or None if they are current)
    valid, new_hash = password_hash.verify_and_update(password, hashed)
    # rehash only for a found user with the right password: a failed login must not
    # overwrite anything, and DUMMY_HASH needs no update
    if user and valid and new_hash:
        user.password_hash = new_hash
        db.commit()
    return user if user and valid else None


@router.post("/login", response_model=Token)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: SessionDep):
    user = authenticate(db, form.username, form.password)
    if user is None:
        # one text for any failure: no hint whether the e-mail or the password is wrong
        raise unauthorized("Incorrect email or password")
    return Token(access_token=create_access_token(user.id, user.token_version))


def get_optional_user(
    token: Annotated[str | None, Depends(oauth2_scheme)], db: SessionDep
) -> User | None:
    if token is None:
        return None  # anonymous: the next step decides
    try:
        user_id, version = read_access_token(token)
    except jwt.InvalidTokenError:
        raise unauthorized("Invalid or expired token") from None
    # the role and the very existence of the user are taken from the database
    user = db.get(User, user_id)
    # no extra query: the row is read anyway; an old version = a revoked token
    if user is None or user.token_version != version:
        raise unauthorized("Invalid or expired token")
    return user


def get_current_user(user: Annotated[User | None, Depends(get_optional_user)]) -> User:
    if user is None:
        raise unauthorized("Not authenticated")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


@router.post("/logout-all", status_code=204)
def logout_all(user: CurrentUser, db: SessionDep):
    """Log out on all devices: every token issued so far stops working."""
    user.token_version += 1
    db.commit()


def require_admin(user: CurrentUser) -> User:
    # the role comes from the database (user.role), not from the token
    if user.role != "admin":
        # 403 without WWW-Authenticate: logging in again changes nothing
        raise HTTPException(403, "Admin role required")
    return user


AdminUser = Annotated[User, Depends(require_admin)]


def can_access_student(user: User, student_id: int) -> bool:
    """An administrator sees everyone, a student only themselves."""
    return user.role == "admin" or user.student_id == student_id
