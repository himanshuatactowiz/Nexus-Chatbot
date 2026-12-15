"""Chat endpoint for natural-language analytics, documentation, and general queries."""

from fastapi import APIRouter, Depends

from app.api.dependencies import get_chat_service, get_current_user_id
from app.models.request import ChatRequest
from app.models.response import ChatResponse
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    user_id: str = Depends(get_current_user_id),
    service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    """Process a user question and return a structured chatbot response."""
    result = service.ask(user_id=user_id, request=payload)
    return ChatResponse(**result)
