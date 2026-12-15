"""Conversation history and per-user session management."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4


@dataclass(frozen=True)
class ConversationMessage:
    """Single message within a user conversation."""

    role: str
    content: str
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class Conversation:
    """Represents an isolated conversation belonging to an authenticated user."""

    conversation_id: str
    user_id: str
    title: str = "New Conversation"
    summary: str = ""
    messages: list[ConversationMessage] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class ConversationManager:
    """In-memory conversation store with strict user_id isolation."""

    def __init__(self) -> None:
        self._conversations: dict[str, Conversation] = {}

    def create_conversation(
        self,
        user_id: str,
        title: str | None = None,
    ) -> Conversation:
        """Create and store a new conversation owned by user_id."""
        if not user_id or not user_id.strip():
            raise ValueError("user_id must be a non-empty string.")

        conv_id = uuid4().hex
        conversation = Conversation(
            conversation_id=conv_id,
            user_id=user_id,
            title=title or "New Conversation",
        )
        self._conversations[conv_id] = conversation
        return conversation

    def get_conversation(
        self,
        conversation_id: str,
        user_id: str,
    ) -> Conversation | None:
        """Return a conversation only if it belongs to user_id."""
        conversation = self._conversations.get(conversation_id)
        if conversation is None or conversation.user_id != user_id:
            return None
        return conversation

    def list_conversations(self, user_id: str) -> list[Conversation]:
        """Return all conversations owned by user_id, newest first."""
        items = [
            conv for conv in self._conversations.values() if conv.user_id == user_id
        ]
        return sorted(items, key=lambda c: c.updated_at, reverse=True)

    def add_message(
        self,
        conversation_id: str,
        user_id: str,
        role: str,
        content: str,
    ) -> ConversationMessage:
        """Append a message to a user's conversation."""
        conversation = self.get_conversation(conversation_id, user_id)
        if conversation is None:
            raise KeyError(f"Conversation '{conversation_id}' not found for user.")

        msg = ConversationMessage(role=role, content=content)
        conversation.messages.append(msg)
        conversation.updated_at = msg.created_at

        if (
            conversation.title == "New Conversation"
            and role == "user"
            and content.strip()
        ):
            conversation.title = content.strip()[:60]

        return msg

    def get_context_messages(
        self,
        conversation_id: str,
        user_id: str,
        system_prompt: str,
        max_messages: int = 12,
    ) -> list[dict[str, str]]:
        """Build LLM-ready messages with system prompt, summary, and recent turns."""
        conversation = self.get_conversation(conversation_id, user_id)
        if conversation is None:
            raise KeyError(f"Conversation '{conversation_id}' not found for user.")

        system_content = system_prompt
        if conversation.summary:
            system_content = (
                f"{system_prompt}\n\n"
                f"Earlier conversation summary:\n{conversation.summary}"
            )

        context: list[dict[str, str]] = [{"role": "system", "content": system_content}]
        recent = conversation.messages[-max_messages:] if max_messages > 0 else []
        for msg in recent:
            context.append({"role": msg.role, "content": msg.content})
        return context

    def delete_conversation(self, conversation_id: str, user_id: str) -> bool:
        """Delete a conversation if owned by user_id."""
        conversation = self.get_conversation(conversation_id, user_id)
        if conversation is None:
            return False
        del self._conversations[conversation_id]
        return True
