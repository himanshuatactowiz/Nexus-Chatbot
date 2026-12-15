"""Tests for ConversationManager user isolation and ConversationSummarizer."""

from app.memory.conversation import ConversationManager
from app.memory.summarizer import ConversationSummarizer


def test_conversation_user_isolation():
    cm = ConversationManager()
    conv = cm.create_conversation("alice")
    cm.add_message(conv.conversation_id, "alice", "user", "Top projects?")

    assert cm.get_conversation(conv.conversation_id, "alice") is not None
    assert cm.get_conversation(conv.conversation_id, "bob") is None
    assert cm.list_conversations("bob") == []
    assert cm.delete_conversation(conv.conversation_id, "bob") is False
    assert cm.delete_conversation(conv.conversation_id, "alice") is True


def test_summarizer_triggers_and_preserves_recent_messages():
    class FakeLLM:
        def chat(self, messages, model=None, temperature=None):
            return "User asked about projects."

    cm = ConversationManager()
    conv = cm.create_conversation("alice")
    for i in range(6):
        cm.add_message(conv.conversation_id, "alice", "user", f"Question {i}")

    summarizer = ConversationSummarizer(llm_client=FakeLLM(), max_messages=4, keep_recent=2)
    assert summarizer.needs_summary(conv) is True
    assert summarizer.summarize_if_needed(conv) is True
    assert conv.summary == "User asked about projects."
    assert len(conv.messages) == 2
    assert conv.messages[0].content == "Question 4"
