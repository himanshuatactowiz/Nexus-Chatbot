"""Routes incoming user questions to the appropriate processing engine."""

from enum import Enum
import re
from typing import Iterable

from app.llm.client import OllamaClient, OllamaClientError


class RequestCategory(str, Enum):
    """Supported request routing categories."""

    DATABASE = "database"
    DOCUMENTATION = "documentation"
    GENERAL = "general"
    WRITE = "write"


DATABASE_KEYWORDS = frozenset({
    "count", "total", "how many", "top", "bottom", "average", "avg", "sum",
    "revenue", "orders", "project", "projects", "task", "tasks", "user", "users",
    "feed", "feeds", "qa", "escalation", "escalations", "leave", "leaves",
    "report", "reports", "chart", "graph", "table", "list",
    "last month", "this month", "today", "trend", "status", "breakdown",
})

DOCUMENTATION_KEYWORDS = frozenset({
    "documentation", "docs", "guide", "how to", "how do i", "what is",
    "explain", "business rule", "policy", "faq", "module", "workflow",
    "manual", "architecture", "setup", "configure",
})


_WRITE_FALLBACK_RE = re.compile(
    r"^(?:please\s+)?(?:can\s+you\s+|could\s+you\s+|i\s+want\s+to\s+|let'?s\s+)?"
    r"(create|add|insert|update|edit|modify|change|assign|delete|remove|drop|truncate|mark|set)\b",
    re.IGNORECASE,
)


class RequestRouter:
    """Classifies user questions into database, documentation, or general chat."""

    def __init__(
        self,
        llm_client: OllamaClient | None = None,
        use_llm_fallback: bool = True,
        collections: Iterable[str] | None = None,
    ) -> None:
        self.llm_client = llm_client
        self.use_llm_fallback = use_llm_fallback
        self.collections = sorted(set(collections)) if collections else []

    def route(self, question: str) -> RequestCategory:
        """Determine which engine should handle the given question.

        Uses dynamic LLM classification when an LLM client is available,
        falling back to keyword heuristics only when offline or on LLM error.
        """
        text = question.lower().strip()
        if not text:
            return RequestCategory.GENERAL

        if self.use_llm_fallback and self.llm_client is not None:
            classified = self._classify_with_llm(question)
            if classified is not None:
                return classified

        return self._classify_with_keywords(text)

    def _classify_with_keywords(self, text: str) -> RequestCategory:
        """Offline heuristic fallback when no LLM client is available."""
        if _WRITE_FALLBACK_RE.search(text):
            return RequestCategory.WRITE
        db_hits = sum(1 for kw in DATABASE_KEYWORDS if kw in text)
        doc_hits = sum(1 for kw in DOCUMENTATION_KEYWORDS if kw in text)

        if db_hits > doc_hits and db_hits > 0:
            return RequestCategory.DATABASE
        if doc_hits > db_hits and doc_hits > 0:
            return RequestCategory.DOCUMENTATION
        if db_hits > 0:
            return RequestCategory.DATABASE
        if doc_hits > 0:
            return RequestCategory.DOCUMENTATION
        return RequestCategory.GENERAL

    def _classify_with_llm(self, question: str) -> RequestCategory | None:
        """Use the local LLM to dynamically classify the question."""
        collections_hint = (
            f"Available MongoDB collections: {', '.join(self.collections)}.\n"
            if self.collections
            else ""
        )
        system_prompt = (
            "You are a request router for Nexus Chatbot. "
            "Classify the user's question into exactly one category word:\n"
            "- write: ANY request asking to create, add, insert, update, edit, modify, "
            "change, assign, delete, remove, or drop records/entities (e.g. 'create a task', "
            "'update status', 'add a user', 'delete project X'). Do NOT use 'write' for "
            "read-only questions like 'who created X?' or 'when was Y updated?'.\n"
            "- database: ANY question asking to read, count, list, filter, or summarize "
            "records, entities, IDs/codes, metrics, statuses, people, or schedules.\n"
            "- documentation: questions asking how the system works, policies, setup, "
            "business rules, or product documentation.\n"
            "- general: greetings, chit-chat, or general knowledge unrelated to company "
            "records or system documentation.\n"
            f"{collections_hint}"
            "Reply with ONLY one word: write, database, documentation, or general."
        )
        try:
            kwargs: dict[str, object] = {"temperature": 0.0}
            if isinstance(self.llm_client, OllamaClient):
                kwargs["think"] = False
                kwargs["num_predict"] = 16
            raw_reply = self.llm_client.chat(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": question},
                ],
                **kwargs,
            )
        except OllamaClientError:
            return None

        cleaned = re.sub(r"<think>.*?</think>", "", raw_reply, flags=re.DOTALL).strip().lower()
        for category in RequestCategory:
            if re.search(rf"\b{category.value}\b", cleaned):
                return category
        return None
