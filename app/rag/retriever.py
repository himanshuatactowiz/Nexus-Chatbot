"""Local vector storage and semantic retrieval for documentation chunks."""

import json
from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import settings
from app.rag.chunker import DocumentChunk
from app.rag.embeddings import OllamaEmbeddings


class DocumentRetriever:
    """Indexes document chunks and retrieves top-k matches using cosine similarity."""

    def __init__(
        self,
        embeddings: OllamaEmbeddings | None = None,
        persist_dir: Path | str | None = None,
    ) -> None:
        self.embeddings = embeddings or OllamaEmbeddings()
        self.persist_dir = Path(persist_dir or settings.chroma_persist_dir)
        self.store_path = self.persist_dir / "vectors.json"
        self._records: dict[str, dict[str, Any]] = self._load_store()

    def index_chunks(self, chunks: list[DocumentChunk]) -> int:
        """Embed and upsert document chunks into the local vector store."""
        if not chunks:
            return 0

        texts = [chunk.content for chunk in chunks]
        vectors = self.embeddings.embed_documents(texts)

        for chunk, vector in zip(chunks, vectors):
            self._records[chunk.chunk_id] = {
                "chunk_id": chunk.chunk_id,
                "content": chunk.content,
                "metadata": chunk.metadata,
                "embedding": vector,
            }

        self._save_store()
        return len(chunks)

    def retrieve(self, query: str, top_k: int = 4) -> list[dict[str, Any]]:
        """Return the top-k most semantically similar chunks for a query."""
        if not query.strip() or not self._records or top_k <= 0:
            return []

        query_vec = np.array(self.embeddings.embed_query(query), dtype=np.float32)
        query_norm = float(np.linalg.norm(query_vec))
        if query_norm == 0.0:
            return []

        records = list(self._records.values())
        matrix = np.array([rec["embedding"] for rec in records], dtype=np.float32)
        norms = np.linalg.norm(matrix, axis=1)

        # Avoid division by zero for any degenerate zero vector
        valid = norms > 0
        scores = np.zeros(len(records), dtype=np.float32)
        scores[valid] = (matrix[valid] @ query_vec) / (norms[valid] * query_norm)

        top_indices = np.argsort(scores)[::-1][:top_k]
        return [
            {
                "chunk_id": records[idx]["chunk_id"],
                "content": records[idx]["content"],
                "metadata": records[idx]["metadata"],
                "score": float(scores[idx]),
            }
            for idx in top_indices
        ]

    def count(self) -> int:
        """Return the number of indexed chunks."""
        return len(self._records)

    def clear(self) -> None:
        """Remove all indexed chunks from memory and disk."""
        self._records.clear()
        if self.store_path.exists():
            self.store_path.unlink()

    def _load_store(self) -> dict[str, dict[str, Any]]:
        """Load persisted vector records from disk if available."""
        if not self.store_path.exists():
            return {}
        data = json.loads(self.store_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}

    def _save_store(self) -> None:
        """Persist vector records to disk."""
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(
            json.dumps(self._records, ensure_ascii=False),
            encoding="utf-8",
        )
