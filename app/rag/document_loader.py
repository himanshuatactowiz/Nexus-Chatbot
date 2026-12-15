"""Loads local documentation files from the knowledge directory."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import BASE_DIR

DEFAULT_DOCUMENTS_DIR = BASE_DIR / "data" / "documents"
SUPPORTED_EXTENSIONS = frozenset({".md", ".txt", ".json"})


@dataclass(frozen=True)
class Document:
    """Represents a loaded documentation file and its metadata."""

    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


class DocumentLoader:
    """Reads supported text/markdown/JSON files from a directory tree."""

    def __init__(
        self,
        documents_dir: Path | str | None = None,
        extensions: set[str] | frozenset[str] | None = None,
    ) -> None:
        self.documents_dir = Path(documents_dir) if documents_dir else DEFAULT_DOCUMENTS_DIR
        self.extensions = (
            frozenset(ext.lower() for ext in extensions)
            if extensions is not None
            else SUPPORTED_EXTENSIONS
        )

    def load(self) -> list[Document]:
        """Load all supported non-empty documents from the configured directory."""
        if not self.documents_dir.exists():
            return []

        documents: list[Document] = []
        for path in sorted(self.documents_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in self.extensions:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore").strip()
            if not text:
                continue
            documents.append(
                Document(
                    content=text,
                    metadata={
                        "source": str(path.relative_to(self.documents_dir)),
                        "filename": path.name,
                        "extension": path.suffix.lower(),
                    },
                )
            )
        return documents
