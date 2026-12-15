"""Health check endpoint."""

from fastapi import APIRouter, Depends

from app.api.dependencies import get_chat_service
from app.models.response import HealthResponse
from app.services.chat_service import ChatService

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("", response_model=HealthResponse)
def health_check(
    service: ChatService = Depends(get_chat_service),
) -> HealthResponse:
    """Return service, Ollama, MongoDB, and RAG index status."""
    return HealthResponse(**service.health_check())
