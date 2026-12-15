"""Routes incoming user questions to the appropriate processing engine."""

from enum import Enum

from app.llm.client import OllamaClient, OllamaClientError


class RequestCategory(str, Enum):
    """Supported request routing categories."""

    DATABASE = "database"
    DOCUMENTATION = "documentation"
    GENERAL = "general"


DATABASE_KEYWORDS = frozenset({
    "count", "total", "how many", "top", "bottom", "average", "avg", "sum",
    "revenue", "orders", "projects", "tasks", "users", "feeds", "qa",
    "escalations", "leaves", "reports", "chart", "graph", "table", "list",
    "last month", "this month", "today", "trend", "status", "breakdown",
})

DOCUMENTATION_KEYWORDS = frozenset({
    "documentation", "docs", "guide", "how to", "how do i", "what is",
    "explain", "business rule", "policy", "faq", "module", "workflow",
    "manual", "architecture", "setup", "configure",
})


class RequestRouter:
    """Classifies user questions into database, documentation, or general chat."""

    def __init__(
        self,
        llm_client: OllamaClient | None = None,
        use_llm_fallback: bool = False,
    ) -> None:
        self.llm_client = llm_client
        self.use_llm_fallback = use_llm_fallback

    def route(self, question: str) -> RequestCategory:
        """Determine which engine should handle the given question."""
        text = question.lower().strip()
        if not text:
            return RequestCategory.GENERAL

        db_hits = sum(1 for kw in DATABASE_KEYWORDS if kw in text)
        doc_hits = sum(1 for kw in DOCUMENTATION_KEYWORDS if kw in text)

        if db_hits > doc_hits and db_hits > 0:
            return RequestCategory.DATABASE
        if doc_hits > db_hits and doc_hits > 0:
            return RequestCategory.DOCUMENTATION

        if self.use_llm_fallback and self.llm_client is not None:
            return self._classify_with_llm(question)

        if db_hits > 0:
            return RequestCategory.DATABASE
        if doc_hits > 0:
            return RequestCategory.DOCUMENTATION
        return RequestCategory.GENERAL

    def _classify_with_llm(self, question: str) -> RequestCategory:
        """Use the local LLM to classify ambiguous questions."""
        try:
            reply = self.llm_client.chat(
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Classify the user question into exactly one word: "
                            "database, documentation, or general."
                        ),
                    },
                    {"role": "user", "content": question},
                ],
                temperature=0.0,
            ).strip().lower()
        except OllamaClientError:
            return RequestCategory.GENERAL

        for category in RequestCategory:
            if category.value in reply:
                return category
        return RequestCategory.GENERAL
