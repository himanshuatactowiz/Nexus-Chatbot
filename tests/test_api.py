"""Tests for FastAPI endpoints using TestClient and a fake ChatService."""

from fastapi.testclient import TestClient

from app.api.dependencies import get_chat_service, get_current_user
from app.core.permissions import AccessContext
from app.core.security import AuthenticatedUser
from app.main import app
from app.memory.conversation import ConversationManager


class FakeChatService:
    """In-memory stub for fast, deterministic API tests."""

    def __init__(self) -> None:
        self.cm = ConversationManager()

    def ask(self, user_id: str, request, access=None):
        conv = self.cm.create_conversation(user_id=user_id, title=request.message)
        self.cm.add_message(conv.conversation_id, user_id, "user", request.message)
        self.cm.add_message(conv.conversation_id, user_id, "assistant", "Echo: " + request.message)
        return {
            "conversation_id": conv.conversation_id,
            "category": "general",
            "answer": "Echo: " + request.message,
            "data": None,
            "sources": [],
        }

    def list_conversations(self, user_id: str):
        return self.cm.list_conversations(user_id)

    def get_conversation(self, conversation_id: str, user_id: str):
        return self.cm.get_conversation(conversation_id, user_id)

    def delete_conversation(self, conversation_id: str, user_id: str) -> bool:
        return self.cm.delete_conversation(conversation_id, user_id)

    def health_check(self):
        return {
            "status": "ok",
            "app_name": "Nexus Chatbot",
            "ollama_available": True,
            "mongodb_available": True,
            "indexed_chunks": 0,
        }

    def close(self) -> None:
        pass


def _fake_user(user_id: str) -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=user_id,
        email=f"{user_id}@example.com",
        name=user_id,
        bot_id="nexus",
        access=AccessContext(
            user_id=user_id,
            role_names=["Developer"],
            min_role_level=6,
            is_super_admin=False,
            is_hr=False,
            see_all_rows=False,
            can_view_full_users=False,
            allowed_collections={"projects", "users"},
            blocked_collections={"baulogs", "loginhistories"},
        ),
    )


def test_api_endpoints_end_to_end():
    fake_service = FakeChatService()
    active_uid = {"id": "u1"}
    app.dependency_overrides[get_chat_service] = lambda: fake_service

    try:
        with TestClient(app) as client:
            health = client.get("/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

            unauth = client.post("/chat", json={"message": "Hello"})
            assert unauth.status_code == 401

            app.dependency_overrides[get_current_user] = lambda: _fake_user(active_uid["id"])

            chat_res = client.post("/chat", json={"message": "Hello Nexus"})
            assert chat_res.status_code == 200
            conv_id = chat_res.json()["conversation_id"]
            assert chat_res.json()["answer"] == "Echo: Hello Nexus"

            convs = client.get("/conversations")
            assert convs.status_code == 200
            assert len(convs.json()) == 1

            active_uid["id"] = "u2"
            other_user = client.get(f"/conversations/{conv_id}")
            assert other_user.status_code == 404

            active_uid["id"] = "u1"
            deleted = client.delete(f"/conversations/{conv_id}")
            assert deleted.status_code == 204
    finally:
        app.dependency_overrides.clear()
