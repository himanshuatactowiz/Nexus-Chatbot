"""Summarizes older conversation turns to keep context within model limits."""

from app.llm.client import OllamaClient, OllamaClientError
from app.memory.conversation import Conversation, ConversationMessage


class ConversationSummarizer:
    """Compresses older conversation messages into a concise running summary."""

    def __init__(
        self,
        llm_client: OllamaClient | None = None,
        max_messages: int = 12,
        keep_recent: int = 6,
    ) -> None:
        if keep_recent < 1 or keep_recent >= max_messages:
            raise ValueError("keep_recent must be >= 1 and < max_messages.")
        self.llm_client = llm_client or OllamaClient()
        self.max_messages = max_messages
        self.keep_recent = keep_recent

    def needs_summary(self, conversation: Conversation) -> bool:
        """Return True when message count exceeds the configured threshold."""
        return len(conversation.messages) > self.max_messages

    def summarize_if_needed(
        self,
        conversation: Conversation,
        model: str | None = None,
    ) -> bool:
        """Summarize older messages in-place if conversation exceeds max_messages."""
        if not self.needs_summary(conversation):
            return False

        older = conversation.messages[: -self.keep_recent]
        recent = conversation.messages[-self.keep_recent :]

        new_summary = self._summarize_messages(
            existing_summary=conversation.summary,
            messages=older,
            model=model,
        )
        conversation.summary = new_summary
        conversation.messages = recent
        return True

    def _summarize_messages(
        self,
        existing_summary: str,
        messages: list[ConversationMessage],
        model: str | None = None,
    ) -> str:
        """Ask the local LLM to merge existing_summary with older messages."""
        transcript = "\n".join(f"{m.role}: {m.content}" for m in messages)
        prompt_parts = []
        if existing_summary:
            prompt_parts.append(f"Previous summary:\n{existing_summary}")
        prompt_parts.append(f"New messages to fold into summary:\n{transcript}")

        try:
            return self.llm_client.chat(
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Summarize the conversation concisely in 3-5 sentences, "
                            "preserving key entities, metrics, and user intent."
                        ),
                    },
                    {"role": "user", "content": "\n\n".join(prompt_parts)},
                ],
                model=model,
                temperature=0.0,
            ).strip()
        except OllamaClientError:
            # Fallback to a deterministic truncated summary if Ollama is unavailable
            fallback = f"{existing_summary}\n{transcript}".strip()
            return fallback[-1000:]
