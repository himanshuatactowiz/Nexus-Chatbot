"""Manages and validates configured Ollama chat and embedding models."""

from app.core.config import settings
from app.llm.client import OllamaClient, OllamaClientError


class ModelManager:
    """Checks availability of configured local models on the Ollama server."""

    def __init__(self, client: OllamaClient | None = None) -> None:
        self.client = client or OllamaClient()

    def get_status(self) -> dict[str, object]:
        """Return configured model names and whether they exist on Ollama."""
        try:
            available = self.client.list_models()
        except OllamaClientError:
            available = []

        chat_model = settings.ollama_model
        embed_model = settings.ollama_embedding_model
        return {
            "available_models": available,
            "chat_model": chat_model,
            "chat_model_ready": self._is_present(chat_model, available),
            "embedding_model": embed_model,
            "embedding_model_ready": self._is_present(embed_model, available),
        }

    @staticmethod
    def _is_present(target: str, available: list[str]) -> bool:
        """Match exact model name or ':latest' tag."""
        return target in available or f"{target}:latest" in available
