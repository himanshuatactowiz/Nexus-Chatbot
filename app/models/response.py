"""Pydantic response schemas for the FastAPI endpoints."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class SourceItem(BaseModel):
    """Documentation chunk reference returned for RAG answers."""

    chunk_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    score: float


class ChatData(BaseModel):
    """Structured database/analytics payload returned for data queries."""

    collection: str
    pipeline: list[dict[str, Any]] | list[list[dict[str, Any]]]
    row_count: int
    table: dict[str, Any]
    metrics: dict[str, Any] = Field(default_factory=dict)
    chart: dict[str, Any] | None = None


class ChatResponse(BaseModel):
    """Standard response returned by the chat endpoint."""

    conversation_id: str
    category: str
    answer: str
    data: ChatData | None = None
    sources: list[SourceItem] = Field(default_factory=list)


class MessageItem(BaseModel):
    """Serialized conversation turn."""

    role: str
    content: str
    created_at: datetime


class ConversationSummary(BaseModel):
    """Metadata summary for a user's conversation."""

    conversation_id: str
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime


class ConversationDetail(BaseModel):
    """Full conversation including messages and running summary."""

    conversation_id: str
    title: str
    summary: str
    messages: list[MessageItem]
    created_at: datetime
    updated_at: datetime


class HealthResponse(BaseModel):
    """Service health status for backend, Ollama, and MongoDB."""

    status: str
    app_name: str
    ollama_available: bool
    mongodb_available: bool
    indexed_chunks: int
