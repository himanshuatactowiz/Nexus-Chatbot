"""Chat endpoint for natural-language analytics, documentation, and general queries."""

from fastapi import APIRouter, Depends

from app.api.dependencies import get_chat_service, get_current_user
from app.core.security import AuthenticatedUser
from app.models.request import ChatRequest
from app.models.response import ChatResponse
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    """Process a user question and return a structured chatbot response."""
    result = service.ask(user_id=user.user_id, request=payload, access=user.access)
    return ChatResponse(**result)
