"""Generates, validates, and executes safe MongoDB aggregation queries."""

from datetime import date, datetime
import json
import re
from typing import Any

from bson import ObjectId
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.database.query_validator import QueryValidationError, QueryValidator
from app.database.schema_manager import SchemaManager
from app.llm.client import OllamaClient, OllamaClientError


class QueryGenerationError(Exception):
    """Raised when natural-language-to-MongoDB query generation or execution fails."""


class QueryGenerator:
    """Translates natural-language questions into validated MongoDB aggregations."""

    def __init__(
        self,
        db: Database,
        llm_client: OllamaClient,
        schema_manager: SchemaManager,
        validator: QueryValidator | None = None,
        max_time_ms: int = 5000,
    ) -> None:
        self.db = db
        self.llm_client = llm_client
        self.schema_manager = schema_manager
        self.validator = validator or QueryValidator(
            allowed_collections=schema_manager.allowed_collections,
            excluded_fields=schema_manager.excluded_fields,
        )
        self.max_time_ms = max_time_ms

    def generate_query(
        self,
        question: str,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Generate and validate a MongoDB collection + aggregation pipeline for a question."""
        schemas = self.schema_manager.get_database_schema(sample_size=5)
        if not schemas:
            raise QueryGenerationError("No accessible collections found in the database.")

        system_prompt = (
            "You are a MongoDB aggregation pipeline generator. "
            "Given the database collections and their field types, output ONLY a valid JSON object "
            'with two keys: "collection" (string) and "pipeline" (non-empty list of MongoDB '
            "aggregation stage objects). Use only read-only stages ($match, $group, $sort, "
            "$limit, $skip, $project, $unwind, $count, $addFields). Do not include markdown or "
            "explanations."
        )
        user_prompt = (
            f"Available schemas:\n{json.dumps(schemas, indent=2)}\n\n"
            f"Question: {question}"
        )

        try:
            raw_reply = self.llm_client.chat(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                model=model,
                temperature=0.0,
            )
        except OllamaClientError as exc:
            raise QueryGenerationError(f"LLM request failed: {exc}") from exc

        parsed = self._parse_json_response(raw_reply)
        collection = parsed.get("collection")
        pipeline = parsed.get("pipeline")

        try:
            validated_pipeline = self.validator.validate(collection, pipeline)
        except QueryValidationError as exc:
            raise QueryGenerationError(f"Generated query failed validation: {exc}") from exc

        return {"collection": collection, "pipeline": validated_pipeline}

    def execute_query(
        self,
        collection: str,
        pipeline: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Validate and execute a read-only aggregation pipeline with a timeout."""
        try:
            validated_pipeline = self.validator.validate(collection, pipeline)
        except QueryValidationError as exc:
            raise QueryGenerationError(f"Query failed validation: {exc}") from exc

        try:
            cursor = self.db[collection].aggregate(
                validated_pipeline,
                maxTimeMS=self.max_time_ms,
            )
            return [self._serialize_doc(doc) for doc in cursor]
        except PyMongoError as exc:
            raise QueryGenerationError(f"MongoDB execution failed: {exc}") from exc

    def ask(self, question: str, model: str | None = None) -> dict[str, Any]:
        """Generate, validate, and execute a query for the given natural-language question."""
        query = self.generate_query(question, model=model)
        results = self.execute_query(query["collection"], query["pipeline"])
        return {
            "collection": query["collection"],
            "pipeline": query["pipeline"],
            "results": results,
        }

    @staticmethod
    def _parse_json_response(raw: str) -> dict[str, Any]:
        """Extract JSON object from LLM output, stripping think tags or code fences."""
        cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
        fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
        if fence_match:
            cleaned = fence_match.group(1)
        else:
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                cleaned = cleaned[start : end + 1]

        try:
            data = json.loads(cleaned)
        except ValueError as exc:
            raise QueryGenerationError("LLM did not return valid JSON.") from exc

        if not isinstance(data, dict):
            raise QueryGenerationError("LLM JSON response must be an object.")
        return data

    @classmethod
    def _serialize_doc(cls, value: Any) -> Any:
        """Convert BSON/datetime values into JSON-serializable Python types."""
        if isinstance(value, ObjectId):
            return str(value)
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        if isinstance(value, dict):
            return {k: cls._serialize_doc(v) for k, v in value.items()}
        if isinstance(value, list):
            return [cls._serialize_doc(item) for item in value]
        return value
