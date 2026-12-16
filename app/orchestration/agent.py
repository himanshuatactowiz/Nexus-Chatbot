"""Central AI orchestration layer coordinating LLM, MongoDB, RAG, and memory."""

import logging
from pathlib import Path
import re
import time
from typing import Any
from uuid import uuid4

from app.analytics.chart_generator import ChartGenerator
from app.analytics.reports import ReportGenerator
from app.core.logging import log_chat_event
from app.core.permissions import AccessContext
from app.database.query_generator import (
    QueryGenerationError,
    QueryGenerator,
    QueryPermissionError,
)
from app.llm.client import OllamaClient, OllamaClientError
from app.llm.prompts import DEFAULT_SYSTEM_PROMPT
from app.memory.conversation import ConversationManager
from app.memory.summarizer import ConversationSummarizer
from app.orchestration.router import RequestCategory, RequestRouter
from app.rag.retriever import DocumentRetriever

logger = logging.getLogger(__name__)


_WRITE_INTENT_RE = re.compile(
    r"\b(delete|remove|drop|truncate|update|modify|alter|insert|add\s+a\s+new|create\s+a\s+new)\b",
    re.IGNORECASE,
)
READ_ONLY_REFUSAL = "I can only read data. I cannot create, update, or delete records."


class OrchestrationAgent:
    """Coordinates routing, retrieval, database analytics, memory, and LLM responses."""

    def __init__(
        self,
        llm_client: OllamaClient | None = None,
        router: RequestRouter | None = None,
        query_generator: QueryGenerator | None = None,
        retriever: DocumentRetriever | None = None,
        conversation_manager: ConversationManager | None = None,
        summarizer: ConversationSummarizer | None = None,
        report_generator: ReportGenerator | None = None,
        chart_generator: ChartGenerator | None = None,
        logs_dir: Path | str | None = None,
    ) -> None:
        self.llm_client = llm_client or OllamaClient()
        self.query_generator = query_generator
        if router is not None:
            self.router = router
        else:
            collections = (
                self.query_generator.schema_manager.list_collections()
                if self.query_generator is not None
                else None
            )
            self.router = RequestRouter(
                llm_client=self.llm_client,
                collections=collections,
            )
        self.retriever = retriever
        self.conversation_manager = conversation_manager or ConversationManager()
        self.summarizer = summarizer or ConversationSummarizer(llm_client=self.llm_client)
        self.report_generator = report_generator or ReportGenerator(llm_client=self.llm_client)
        self.chart_generator = chart_generator or ChartGenerator()
        self.logs_dir = logs_dir

    def handle_message(
        self,
        user_id: str,
        question: str,
        conversation_id: str | None = None,
        include_chart: bool = False,
        chart_type: str = "bar",
        access: AccessContext | None = None,
    ) -> dict[str, Any]:
        """Process a user question end-to-end and log every step."""
        request_id = uuid4().hex[:12]
        started = time.perf_counter()
        steps: list[dict[str, Any]] = []
        status = "ok"

        conv = (
            self.conversation_manager.get_conversation(conversation_id, user_id)
            if conversation_id
            else None
        )
        is_new_conversation = conv is None
        if conv is None:
            conv = self.conversation_manager.create_conversation(user_id=user_id)

        steps.append({
            "step": "conversation",
            "conversation_id": conv.conversation_id,
            "created": is_new_conversation,
        })

        self.conversation_manager.add_message(
            conv.conversation_id, user_id, "user", question
        )

        if _WRITE_INTENT_RE.search(question):
            steps.append({"step": "route", "category": "general", "method": "read_only_guard"})
            answer = READ_ONLY_REFUSAL
            self.conversation_manager.add_message(
                conv.conversation_id, user_id, "assistant", answer
            )
            return {
                "conversation_id": conv.conversation_id,
                "category": "general",
                "answer": answer,
                "data": None,
                "sources": [],
            }

        category = self.router.route(question)
        steps.append({"step": "route", "category": category.value})

        if category == RequestCategory.WRITE:
            answer = READ_ONLY_REFUSAL
            self.conversation_manager.add_message(
                conv.conversation_id, user_id, "assistant", answer
            )
            return {
                "conversation_id": conv.conversation_id,
                "category": "general",
                "answer": answer,
                "data": None,
                "sources": [],
            }

        data: dict[str, Any] | None = None
        sources: list[dict[str, Any]] = []

        if category == RequestCategory.DATABASE and self.query_generator is not None:
            prior_messages = [
                {"role": m.role, "content": m.content}
                for m in conv.messages[:-1]
            ]
            answer, data, db_steps, ok = self._handle_database(
                question,
                include_chart=include_chart,
                chart_type=chart_type,
                history=prior_messages,
                access=access,
            )
            steps.extend(db_steps)
            if not ok:
                status = "error"
        elif category == RequestCategory.DOCUMENTATION and self.retriever is not None:
            answer, sources, rag_steps, ok = self._handle_documentation(
                conv.conversation_id, user_id, question
            )
            steps.extend(rag_steps)
            if not ok:
                status = "error"
        else:
            answer, gen_steps, ok = self._handle_general(conv.conversation_id, user_id)
            steps.extend(gen_steps)
            if not ok:
                status = "error"

        self.conversation_manager.add_message(
            conv.conversation_id, user_id, "assistant", answer
        )
        summarized = self.summarizer.summarize_if_needed(conv)
        steps.append({"step": "memory_summarize", "summarized": summarized})

        duration_ms = round((time.perf_counter() - started) * 1000, 2)

        logger.info(
            "chat request_id=%s user_id=%s conv_id=%s category=%s status=%s duration_ms=%.2f",
            request_id,
            user_id,
            conv.conversation_id,
            category.value,
            status,
            duration_ms,
        )
        log_chat_event(
            {
                "request_id": request_id,
                "user_id": user_id,
                "conversation_id": conv.conversation_id,
                "question": question,
                "category": category.value,
                "status": status,
                "duration_ms": duration_ms,
                "steps": steps,
                "answer": answer,
            },
            logs_dir=self.logs_dir,
        )

        return {
            "conversation_id": conv.conversation_id,
            "category": category.value,
            "answer": answer,
            "data": data,
            "sources": sources,
        }

    def _handle_database(
        self,
        question: str,
        include_chart: bool,
        chart_type: str,
        history: list[dict[str, str]] | None = None,
        access: AccessContext | None = None,
    ) -> tuple[str, dict[str, Any] | None, list[dict[str, Any]], bool]:
        """Run natural-language MongoDB query generation, reporting, and charting."""
        steps: list[dict[str, Any]] = []
        try:
            query_result = self.query_generator.ask(
                question, history=history, access=access
            )
        except QueryPermissionError as exc:
            steps.append({"step": "mongodb_query", "error": str(exc), "access_denied": True})
            return f"Access denied: {exc}", None, steps, False
        except QueryGenerationError as exc:
            steps.append({"step": "mongodb_query", "error": str(exc)})
            return f"Could not query the database: {exc}", None, steps, False

        records = query_result["results"]
        steps.append({
            "step": "mongodb_query",
            "collection": query_result["collection"],
            "pipeline": query_result["pipeline"],
            "row_count": len(records),
        })

        report = self.report_generator.generate_report(
            question=question,
            records=records,
            explain=True,
        )
        chart = (
            self.chart_generator.generate_chart(records, chart_type=chart_type)
            if include_chart
            else None
        )
        steps.append({
            "step": "analytics",
            "include_chart": include_chart,
            "chart_generated": chart is not None,
        })

        payload = {
            "collection": query_result["collection"],
            "pipeline": query_result["pipeline"],
            "row_count": report["row_count"],
            "table": report["table"],
            "metrics": report["metrics"],
            "chart": chart,
        }
        return report["summary_text"], payload, steps, True

    def _handle_documentation(
        self,
        conversation_id: str,
        user_id: str,
        question: str,
    ) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]], bool]:
        """Retrieve relevant documentation chunks and answer using the local LLM."""
        steps: list[dict[str, Any]] = []
        matches = self.retriever.retrieve(question, top_k=4)
        steps.append({
            "step": "rag_retrieve",
            "match_count": len(matches),
            "chunk_ids": [m["chunk_id"] for m in matches],
        })

        if not matches:
            answer, gen_steps, ok = self._handle_general(conversation_id, user_id)
            return answer, [], steps + gen_steps, ok

        context_blocks = "\n\n".join(
            f"[{m['chunk_id']}]\n{m['content']}" for m in matches
        )
        rag_system_prompt = (
            f"{DEFAULT_SYSTEM_PROMPT}\n\n"
            "Use the following documentation excerpts to answer the user's question:\n"
            f"{context_blocks}"
        )
        messages = self.conversation_manager.get_context_messages(
            conversation_id=conversation_id,
            user_id=user_id,
            system_prompt=rag_system_prompt,
        )
        try:
            answer = self.llm_client.chat(messages)
            steps.append({"step": "llm_chat", "model": self.llm_client.model, "mode": "rag"})
            ok = True
        except OllamaClientError as exc:
            answer = f"LLM error while answering from documentation: {exc}"
            steps.append({"step": "llm_chat", "error": str(exc), "mode": "rag"})
            ok = False

        sources = [
            {
                "chunk_id": m["chunk_id"],
                "metadata": m["metadata"],
                "score": m["score"],
            }
            for m in matches
        ]
        return answer, sources, steps, ok

    def _handle_general(
        self,
        conversation_id: str,
        user_id: str,
    ) -> tuple[str, list[dict[str, Any]], bool]:
        """Answer general questions using conversation memory and the local LLM."""
        messages = self.conversation_manager.get_context_messages(
            conversation_id=conversation_id,
            user_id=user_id,
            system_prompt=DEFAULT_SYSTEM_PROMPT,
        )
        try:
            answer = self.llm_client.chat(messages)
            return answer, [{"step": "llm_chat", "model": self.llm_client.model, "mode": "general"}], True
        except OllamaClientError as exc:
            return f"LLM error: {exc}", [{"step": "llm_chat", "error": str(exc), "mode": "general"}], False
