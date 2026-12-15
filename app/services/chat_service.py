"""Application service layer wiring orchestration, database, RAG, and memory."""

from typing import Any

from app.core.config import settings
from app.database.connection import MongoConnectionError, MongoDatabase
from app.database.query_generator import QueryGenerator
from app.database.schema_manager import SchemaManager
from app.llm.client import OllamaClient
from app.memory.conversation import Conversation, ConversationManager
from app.models.request import ChatRequest
from app.orchestration.agent import OrchestrationAgent
from app.rag.retriever import DocumentRetriever


class ChatService:
    """High-level service used by FastAPI routes to handle chat and conversations."""

    def __init__(self) -> None:
        self.llm_client = OllamaClient()
        self.mongo = MongoDatabase()
        self.retriever = DocumentRetriever()
        self.conversation_manager = ConversationManager()

        query_generator: QueryGenerator | None = None
        if self.mongo.ping():
            try:
                db = self.mongo.get_database()
                schema_manager = SchemaManager(db)
                query_generator = QueryGenerator(
                    db=db,
                    llm_client=self.llm_client,
                    schema_manager=schema_manager,
                )
            except MongoConnectionError:
                query_generator = None

        self.agent = OrchestrationAgent(
            llm_client=self.llm_client,
            query_generator=query_generator,
            retriever=self.retriever,
            conversation_manager=self.conversation_manager,
        )

    def ask(self, user_id: str, request: ChatRequest) -> dict[str, Any]:
        """Process a chat request for an authenticated user."""
        return self.agent.handle_message(
            user_id=user_id,
            question=request.message,
            conversation_id=request.conversation_id,
            include_chart=request.include_chart,
            chart_type=request.chart_type,
        )

    def list_conversations(self, user_id: str) -> list[Conversation]:
        """List conversations belonging to user_id."""
        return self.conversation_manager.list_conversations(user_id)

    def get_conversation(
        self,
        conversation_id: str,
        user_id: str,
    ) -> Conversation | None:
        """Retrieve a specific conversation owned by user_id."""
        return self.conversation_manager.get_conversation(conversation_id, user_id)

    def delete_conversation(self, conversation_id: str, user_id: str) -> bool:
        """Delete a specific conversation owned by user_id."""
        return self.conversation_manager.delete_conversation(conversation_id, user_id)

    def health_check(self) -> dict[str, Any]:
        """Check connectivity to Ollama and MongoDB plus indexed RAG chunk count."""
        ollama_ok = self.llm_client.is_available()
        mongo_ok = self.mongo.ping()
        status = "ok" if (ollama_ok and mongo_ok) else "degraded"
        return {
            "status": status,
            "app_name": settings.app_name,
            "ollama_available": ollama_ok,
            "mongodb_available": mongo_ok,
            "indexed_chunks": self.retriever.count(),
        }

    def close(self) -> None:
        """Release database resources on shutdown."""
        self.mongo.close()
