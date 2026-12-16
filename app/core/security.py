"""Authentication, JWT token management, login rate limiting, and user resolution."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
import time
from typing import Any

import bcrypt
from bson import ObjectId
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from pymongo.database import Database

from app.core.config import settings
from app.core.permissions import AccessContext, build_access_context

_bearer_scheme = HTTPBearer(auto_error=False)

_MAX_LOGIN_FAILURES = 5
_FAILURE_WINDOW_S = 300.0
_failed_logins: dict[str, list[float]] = {}


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified user and live-reloaded permissions for the current request."""

    user_id: str
    email: str
    name: str
    bot_id: str
    access: AccessContext


def _check_rate_limit(key: str) -> None:
    now = time.monotonic()
    attempts = [t for t in _failed_logins.get(key, []) if now - t < _FAILURE_WINDOW_S]
    _failed_logins[key] = attempts
    if len(attempts) >= _MAX_LOGIN_FAILURES:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please wait a few minutes and try again.",
        )


def _record_failure(key: str) -> None:
    now = time.monotonic()
    attempts = [t for t in _failed_logins.get(key, []) if now - t < _FAILURE_WINDOW_S]
    attempts.append(now)
    _failed_logins[key] = attempts


def _clear_failures(key: str) -> None:
    _failed_logins.pop(key, None)


def authenticate_user(
    db: Database,
    email: str,
    password: str,
    bot_id: str,
    client_ip: str = "unknown",
) -> AuthenticatedUser:
    """Verify email (case-insensitive) and bcrypt password, rejecting disabled accounts."""
    normalized_email = email.strip().lower()
    rate_key = f"{bot_id}:{client_ip}:{normalized_email}"
    _check_rate_limit(rate_key)

    if not normalized_email or not password:
        _record_failure(rate_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    user_doc = db["users"].find_one(
        {"email": {"$regex": f"^{re.escape(normalized_email)}$", "$options": "i"}},
        {"originalPassword": 0, "UserKey": 0, "forgotPasswordOtp": 0},
    )
    if not user_doc:
        _record_failure(rate_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if user_doc.get("status") is False:
        _record_failure(rate_key)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled.",
        )

    hashed = user_doc.get("password") or ""
    valid_pw = False
    if isinstance(hashed, str) and hashed:
        try:
            valid_pw = bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
        except ValueError:
            valid_pw = False

    if not valid_pw:
        _record_failure(rate_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    _clear_failures(rate_key)
    access = build_access_context(db, user_doc)
    return AuthenticatedUser(
        user_id=str(user_doc["_id"]),
        email=str(user_doc.get("email", "")),
        name=str(user_doc.get("name", "")),
        bot_id=bot_id,
        access=access,
    )


def create_access_token(user_id: str, bot_id: str) -> str:
    """Issue a signed 8-hour JWT bound to a specific bot profile."""
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "bot": bot_id,
        "iat": now,
        "exp": now + timedelta(hours=settings.jwt_expire_hours),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str, expected_bot_id: str) -> str:
    """Decode and validate a JWT, ensuring it belongs to expected_bot_id."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc

    if payload.get("bot") != expected_bot_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is not valid for this chatbot.",
        )

    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject.",
        )
    return sub.strip()


def load_authenticated_user(db: Database, user_id: str, bot_id: str) -> AuthenticatedUser:
    """Reload user and roles from MongoDB on every request so role changes apply immediately."""
    if not ObjectId.is_valid(user_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user identifier.",
        )
    user_doc = db["users"].find_one(
        {"_id": ObjectId(user_id)},
        {"password": 0, "originalPassword": 0, "UserKey": 0, "forgotPasswordOtp": 0},
    )
    if not user_doc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found.",
        )
    if user_doc.get("status") is False:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled.",
        )
    access = build_access_context(db, user_doc)
    return AuthenticatedUser(
        user_id=str(user_doc["_id"]),
        email=str(user_doc.get("email", "")),
        name=str(user_doc.get("name", "")),
        bot_id=bot_id,
        access=access,
    )


def get_current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> str:
    """Lightweight token check returning user_id (prefer get_current_user when DB is needed)."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token.",
        )
    return decode_access_token(credentials.credentials, expected_bot_id="nexus")
