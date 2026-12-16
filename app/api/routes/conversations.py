"""Endpoints for listing, inspecting, and deleting user conversations."""

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.dependencies import get_chat_service, get_current_user
from app.core.security import AuthenticatedUser
from app.models.response import ConversationDetail, ConversationSummary, MessageItem
from app.services.chat_service import ChatService

router = APIRouter(prefix="/conversations", tags=["Conversations"])


@router.get("", response_model=list[ConversationSummary])
def list_conversations(
    user: AuthenticatedUser = Depends(get_current_user),
    service: ChatService = Depends(get_chat_service),
) -> list[ConversationSummary]:
    """List all conversations owned by the authenticated user."""
    items = service.list_conversations(user.user_id)
    return [
        ConversationSummary(
            conversation_id=conv.conversation_id,
            title=conv.title,
            message_count=len(conv.messages),
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        )
        for conv in items
    ]


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ChatService = Depends(get_chat_service),
) -> ConversationDetail:
    """Return full details and messages for a specific user conversation."""
    conv = service.get_conversation(conversation_id, user.user_id)
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    return ConversationDetail(
        conversation_id=conv.conversation_id,
        title=conv.title,
        summary=conv.summary,
        messages=[
            MessageItem(
                role=msg.role,
                content=msg.content,
                created_at=msg.created_at,
            )
            for msg in conv.messages
        ],
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ChatService = Depends(get_chat_service),
) -> Response:
    """Delete a conversation owned by the authenticated user."""
    deleted = service.delete_conversation(conversation_id, user.user_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
