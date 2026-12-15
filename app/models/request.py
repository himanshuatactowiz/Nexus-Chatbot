"""Pydantic request schemas for the FastAPI endpoints."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    """Incoming user chat message payload."""

    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None)
    include_chart: bool = Field(default=False)
    chart_type: Literal["bar", "line", "pie"] = Field(default="bar")

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        """Ensure message is not blank whitespace."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("message must not be empty or whitespace.")
        return cleaned
