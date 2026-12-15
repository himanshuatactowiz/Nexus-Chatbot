"""Tests for RAG DocumentLoader, TextChunker, and DocumentRetriever."""

from app.rag.chunker import TextChunker
from app.rag.document_loader import DocumentLoader
from app.rag.retriever import DocumentRetriever


class FakeEmbeddings:
    """Deterministic 2D embeddings for fast offline unit tests."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        lower = text.lower()
        return [
            float(lower.count("mongodb") + 0.1),
            float(lower.count("ollama") + 0.1),
        ]


def test_loader_chunker_and_retriever_roundtrip(tmp_path):
    doc_dir = tmp_path / "docs"
    doc_dir.mkdir()
    (doc_dir / "db.md").write_text("MongoDB stores dashboard collections.", encoding="utf-8")
    (doc_dir / "ai.md").write_text("Ollama runs local LLM models on Mac.", encoding="utf-8")

    docs = DocumentLoader(documents_dir=doc_dir).load()
    assert len(docs) == 2

    chunks = TextChunker(chunk_size=100, chunk_overlap=20).chunk_documents(docs)
    assert len(chunks) == 2

    store_dir = tmp_path / "store"
    retriever = DocumentRetriever(embeddings=FakeEmbeddings(), persist_dir=store_dir)
    assert retriever.index_chunks(chunks) == 2
    assert retriever.count() == 2

    matches = retriever.retrieve("How does Ollama run?", top_k=1)
    assert len(matches) == 1
    assert matches[0]["metadata"]["filename"] == "ai.md"
