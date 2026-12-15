"""Shared FastAPI dependencies for routes."""

from app.core.security import get_current_user_id
from app.services.chat_service import ChatService

_chat_service: ChatService | None = None


def get_chat_service() -> ChatService:
    """Return the singleton ChatService instance."""
    global _chat_service
    if _chat_service is None:
        _chat_service = ChatService()
    return _chat_service


def close_chat_service() -> None:
    """Close and reset the singleton ChatService on application shutdown."""
    global _chat_service
    if _chat_service is not None:
        _chat_service.close()
        _chat_service = None


__all__ = ["get_chat_service", "close_chat_service", "get_current_user_id"]
