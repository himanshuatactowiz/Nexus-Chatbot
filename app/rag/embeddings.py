"""Local embedding generation via Ollama."""

import httpx

from app.core.config import settings


class EmbeddingError(Exception):
    """Raised when generating embeddings via Ollama fails."""


class OllamaEmbeddings:
    """Generates vector embeddings using a locally hosted Ollama embedding model."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: int | None = None,
    ) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_embedding_model
        self.timeout = timeout if timeout is not None else settings.ollama_timeout

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Generate embedding vectors for a list of document texts."""
        if not texts:
            return []

        url = f"{self.base_url}/api/embed"
        payload = {"model": self.model, "input": texts}

        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            raise EmbeddingError(
                f"Ollama embedding request timed out after {self.timeout}s ({url})."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise EmbeddingError(
                f"Ollama returned HTTP {exc.response.status_code} for {url}: {exc.response.text}"
            ) from exc
        except httpx.HTTPError as exc:
            raise EmbeddingError(f"Could not connect to Ollama at {url}: {exc}") from exc
        except ValueError as exc:
            raise EmbeddingError(f"Invalid JSON response from Ollama at {url}.") from exc

        embeddings = data.get("embeddings")
        if not isinstance(embeddings, list) or len(embeddings) != len(texts):
            raise EmbeddingError("Unexpected embeddings payload returned by Ollama /api/embed.")
        return embeddings

    def embed_query(self, text: str) -> list[float]:
        """Generate an embedding vector for a single query string."""
        vectors = self.embed_documents([text])
        return vectors[0]
