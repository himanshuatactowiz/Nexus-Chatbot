"""Authentication endpoints for email/password login and current-user access inspection."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.api.dependencies import get_chat_service, get_current_user
from app.core.security import AuthenticatedUser, authenticate_user, create_access_token
from app.services.chat_service import ChatService

router = APIRouter(prefix="/auth", tags=["Auth"])


class LoginRequest(BaseModel):
    """Email and password login payload."""

    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=1)


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    service: ChatService = Depends(get_chat_service),
) -> dict[str, Any]:
    """Authenticate with email + password against the selected bot's users collection."""
    if not service.mongo.ping():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable.",
        )
    db = service.mongo.get_database()
    client_ip = request.client.host if request.client else "unknown"
    user = authenticate_user(
        db=db,
        email=payload.email,
        password=payload.password,
        bot_id=service.bot_profile.bot_id,
        client_ip=client_ip,
    )
    token = create_access_token(user.user_id, service.bot_profile.bot_id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "bot": service.bot_profile.bot_id,
        "user": {
            "user_id": user.user_id,
            "email": user.email,
            "name": user.name,
            "access": user.access.to_summary(),
        },
    }


@router.get("/me")
def me(user: AuthenticatedUser = Depends(get_current_user)) -> dict[str, Any]:
    """Return the authenticated user's profile and live-reloaded role permissions."""
    return {
        "user_id": user.user_id,
        "email": user.email,
        "name": user.name,
        "bot": user.bot_id,
        "access": user.access.to_summary(),
    }
