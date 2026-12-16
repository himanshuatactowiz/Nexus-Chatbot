"""Shared FastAPI dependencies for per-bot ChatService and user resolution."""

from typing import Annotated

from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.bots.registry import get_bot_profile
from app.core.security import (
    AuthenticatedUser,
    decode_access_token,
    get_current_user_id,
    load_authenticated_user,
)
from app.services.chat_service import ChatService

_bearer_scheme = HTTPBearer(auto_error=False)
_chat_services: dict[str, ChatService] = {}


def get_chat_service(
    bot: Annotated[
        str | None,
        Query(description="Bot profile id (e.g. nexus, tms)"),
    ] = None,
) -> ChatService:
    """Return the cached ChatService instance for the requested bot."""
    profile = get_bot_profile(bot)
    service = _chat_services.get(profile.bot_id)
    if service is None:
        service = ChatService(bot_profile=profile)
        _chat_services[profile.bot_id] = service
    return service


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    service: ChatService = Depends(get_chat_service),
) -> AuthenticatedUser:
    """Validate Bearer JWT for the active bot and reload user + roles from MongoDB."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token.",
        )
    user_id = decode_access_token(
        credentials.credentials,
        expected_bot_id=service.bot_profile.bot_id,
    )
    if not service.mongo.ping():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable.",
        )
    db = service.mongo.get_database()
    return load_authenticated_user(db, user_id=user_id, bot_id=service.bot_profile.bot_id)


def close_chat_service() -> None:
    """Close and reset all cached ChatService instances on application shutdown."""
    for service in _chat_services.values():
        service.close()
    _chat_services.clear()


__all__ = [
    "get_chat_service",
    "get_current_user",
    "close_chat_service",
    "get_current_user_id",
]
