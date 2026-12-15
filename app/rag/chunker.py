"""Splits loaded documents into overlapping chunks for embedding."""

from dataclasses import dataclass, field
from typing import Any

from app.rag.document_loader import Document


@dataclass(frozen=True)
class DocumentChunk:
    """Represents a single chunk of a document ready for embedding."""

    chunk_id: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


class TextChunker:
    """Splits documents into overlapping character-window chunks."""

    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 150) -> None:
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive.")
        if chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be >= 0 and < chunk_size.")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk_text(self, text: str) -> list[str]:
        """Split raw text into overlapping chunks, preferring word boundaries."""
        cleaned = text.strip()
        if not cleaned:
            return []
        if len(cleaned) <= self.chunk_size:
            return [cleaned]

        chunks: list[str] = []
        start = 0
        step = self.chunk_size - self.chunk_overlap

        while start < len(cleaned):
            end = min(start + self.chunk_size, len(cleaned))
            if end < len(cleaned):
                split_at = cleaned.rfind(" ", start, end)
                if split_at > start + (self.chunk_size // 2):
                    end = split_at

            chunk = cleaned[start:end].strip()
            if chunk:
                chunks.append(chunk)

            if end >= len(cleaned):
                break
            start = max(start + 1, end - self.chunk_overlap) if end > start + step else start + step

        return chunks

    def chunk_documents(self, documents: list[Document]) -> list[DocumentChunk]:
        """Split a list of Document objects into DocumentChunk objects."""
        result: list[DocumentChunk] = []
        for doc in documents:
            source = str(doc.metadata.get("source", "unknown"))
            pieces = self.chunk_text(doc.content)
            for idx, piece in enumerate(pieces):
                chunk_meta = {**doc.metadata, "chunk_index": idx}
                result.append(
                    DocumentChunk(
                        chunk_id=f"{source}::chunk_{idx}",
                        content=piece,
                        metadata=chunk_meta,
                    )
                )
        return result
