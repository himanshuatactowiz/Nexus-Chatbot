"""Generates, validates, and executes safe MongoDB aggregation queries."""

from datetime import date, datetime
import json
import re
from typing import Any

from bson import ObjectId
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.database.query_validator import QueryValidationError, QueryValidator
from app.database.schema_manager import SchemaManager, _USER_REF_FIELDS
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
        history: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        """Generate and validate a MongoDB collection + aggregation pipeline for a question."""
        schemas = self._select_relevant_schemas(question, model=model, history=history)

        system_prompt = (
            "You are a MongoDB aggregation pipeline generator. "
            "Given the database collections, their field types, optional enum 'values', and "
            "foreign-key 'ref' hints (e.g. 'users._id'), output ONLY a valid JSON object "
            'with two keys: "collection" (string) and "pipeline" (non-empty list of MongoDB '
            "aggregation stage objects). Use only read-only stages ($match, $group, $sort, "
            "$limit, $skip, $project, $unwind, $count, $addFields, $lookup).\n"
            "Rules:\n"
            "1. When filtering by a referenced entity (e.g. a developer/user name on a project, "
            "or a projectCode on feeds/qafiles), use $lookup (matching localField to foreignField) "
            "instead of matching a name string against an ObjectId field.\n"
            "2. On 'projects', 'createdBy' is only the record creator — actual team members are "
            "stored in role arrays (developers, teamLead, bauPerson, primaryprojectManager, "
            "secondaryprojectManager, csprojectManager, projectCoordinator, QaManager, "
            "primaryQATeamLead, secondaryQATeamLead, primaryQaPerson, secondaryQaPerson). "
            "If the question specifies a role (e.g. 'as a developer', 'team lead', 'QA'), filter "
            "ONLY on that specific field; only combine role arrays with $addFields + $concatArrays "
            "(using $ifNull: ['$field', []]) when no specific role is named (e.g. 'handled by').\n"
            "3. When matching human names or partial text, use case-insensitive $regex "
            '(e.g. {"$regex": "ravindrapal.*rathor", "$options": "i"}) rather than exact equality.\n'
            "4. When a field provides 'values', ONLY filter using values from that list.\n"
            "Do not include markdown or explanations."
        )
        history_block = self._format_history(history)
        user_prompt = (
            f"Available schemas:\n{json.dumps(schemas, indent=2)}\n\n"
            f"{history_block}"
            f"Question: {question}"
        )

        try:
            kwargs: dict[str, Any] = {"model": model, "temperature": 0.0}
            if isinstance(self.llm_client, OllamaClient):
                kwargs["think"] = False
                kwargs["num_predict"] = 1024
                kwargs["num_ctx"] = 8192
            raw_reply = self.llm_client.chat(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                **kwargs,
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

    def _select_relevant_schemas(
        self,
        question: str,
        model: str | None = None,
        max_collections: int = 3,
        history: list[dict[str, str]] | None = None,
    ) -> dict[str, dict[str, list[str]]]:
        """Narrow down schemas to relevant collections so large databases fit the LLM context."""
        collections = self.schema_manager.list_collections()
        if not collections:
            raise QueryGenerationError("No accessible collections found in the database.")

        if len(collections) <= 5:
            return self.schema_manager.get_database_schema(sample_size=5)

        selector_prompt = (
            "Select the 1 to 3 most relevant MongoDB collection names for the user's question. "
            "If the question mentions a person's name (developer, QA, manager), include 'users' "
            "alongside the main collection. If it mentions delays, include 'qafiles', 'feeds', "
            "or 'projects' as needed. "
            "Output ONLY a JSON array of collection name strings from the provided list."
        )
        history_block = self._format_history(history)
        try:
            kwargs: dict[str, Any] = {"model": model, "temperature": 0.0}
            if isinstance(self.llm_client, OllamaClient):
                kwargs["think"] = False
                kwargs["num_predict"] = 64
            raw = self.llm_client.chat(
                messages=[
                    {"role": "system", "content": selector_prompt},
                    {
                        "role": "user",
                        "content": (
                            f"Collections: {', '.join(collections)}\n"
                            f"{history_block}"
                            f"Question: {question}"
                        ),
                    },
                ],
                **kwargs,
            )
            cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
            match = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
            selected = json.loads(match.group(0)) if match else []
        except (OllamaClientError, ValueError, TypeError):
            selected = []

        valid_set = set(collections)
        chosen = [c for c in selected if isinstance(c, str) and c in valid_set][:max_collections]
        schema_fn = getattr(
            self.schema_manager,
            "get_rich_collection_schema",
            self.schema_manager.get_collection_schema,
        )
        if chosen:
            return {name: schema_fn(name, sample_size=5) for name in chosen}

        # Fallback: compact top-level fields only across all collections.
        return {
            name: {
                field: types
                for field, types in self.schema_manager.get_collection_schema(
                    name, sample_size=5
                ).items()
                if "." not in field
            }
            for name in collections
        }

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
            records = [self._serialize_doc(doc) for doc in cursor]
            return self._resolve_user_and_project_refs(records)
        except PyMongoError as exc:
            raise QueryGenerationError(f"MongoDB execution failed: {exc}") from exc

    def ask(
        self,
        question: str,
        model: str | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        """Generate, validate, and execute a query for the given natural-language question."""
        query = self.generate_query(question, model=model, history=history)
        results = self.execute_query(query["collection"], query["pipeline"])
        return {
            "collection": query["collection"],
            "pipeline": query["pipeline"],
            "results": results,
        }

    @staticmethod
    def _format_history(history: list[dict[str, str]] | None) -> str:
        """Format recent conversation turns for resolving follow-up references."""
        if not history:
            return ""
        lines = [
            f"{m.get('role', 'user')}: {m.get('content', '')}"
            for m in history[-6:]
            if m.get("content")
        ]
        return ("Conversation context:\n" + "\n".join(lines) + "\n\n") if lines else ""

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

    def _resolve_user_and_project_refs(
        self,
        records: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Batch-resolve user and project ObjectId strings in records into readable names."""
        if self.db is None or not records:
            return records

        user_ids: set[str] = set()
        project_ids: set[str] = set()
        self._collect_ref_ids(records[:20], user_ids, project_ids)

        id_map: dict[str, str] = {}
        if user_ids:
            oids = [ObjectId(x) for x in user_ids if ObjectId.is_valid(x)]
            if oids:
                for u in self.db["users"].find({"_id": {"$in": oids}}, {"name": 1}):
                    if u.get("name"):
                        id_map[str(u["_id"])] = str(u["name"])
        if project_ids:
            oids = [ObjectId(x) for x in project_ids if ObjectId.is_valid(x)]
            if oids:
                for p in self.db["projects"].find(
                    {"_id": {"$in": oids}}, {"projectCode": 1, "projectName": 1}
                ):
                    label = p.get("projectCode") or p.get("projectName")
                    if label:
                        id_map[str(p["_id"])] = str(label)

        if not id_map:
            return records
        return [self._replace_ref_ids(rec, id_map) for rec in records]

    @classmethod
    def _collect_ref_ids(
        cls,
        value: Any,
        user_ids: set[str],
        project_ids: set[str],
        field_name: str = "",
    ) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                cls._collect_ref_ids(v, user_ids, project_ids, field_name=k)
        elif isinstance(value, list):
            for item in value:
                cls._collect_ref_ids(item, user_ids, project_ids, field_name=field_name)
        elif isinstance(value, str) and len(value) == 24 and ObjectId.is_valid(value):
            if field_name in _USER_REF_FIELDS:
                user_ids.add(value)
            elif field_name in ("projectId", "project"):
                project_ids.add(value)

    @classmethod
    def _replace_ref_ids(
        cls,
        value: Any,
        id_map: dict[str, str],
        field_name: str = "",
    ) -> Any:
        if isinstance(value, dict):
            return {
                k: cls._replace_ref_ids(v, id_map, field_name=k)
                for k, v in value.items()
            }
        if isinstance(value, list):
            return [
                cls._replace_ref_ids(item, id_map, field_name=field_name)
                for item in value
            ]
        if (
            isinstance(value, str)
            and (field_name in _USER_REF_FIELDS or field_name in ("projectId", "project"))
            and value in id_map
        ):
            return id_map[value]
        return value
