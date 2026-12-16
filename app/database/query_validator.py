"""Validates generated MongoDB aggregation pipelines for read-only safety."""

from typing import Any

from app.database.schema_manager import DEFAULT_EXCLUDED_FIELDS

ALLOWED_STAGES = frozenset({
    "$match",
    "$group",
    "$sort",
    "$limit",
    "$skip",
    "$project",
    "$unwind",
    "$count",
    "$addFields",
    "$lookup",
})

DISALLOWED_OPERATORS = frozenset({
    "$where",
    "$function",
    "$accumulator",
    "$out",
    "$merge",
    "$unionWith",
})


class QueryValidationError(Exception):
    """Raised when a generated MongoDB query violates safety rules."""


class QueryValidator:
    """Enforces collection allowlists, read-only stages, field exclusions, and limits."""

    def __init__(
        self,
        allowed_collections: set[str] | None = None,
        excluded_fields: set[str] | None = None,
        max_limit: int = 100,
    ) -> None:
        self.allowed_collections = allowed_collections
        self.excluded_fields = (
            excluded_fields if excluded_fields is not None else set(DEFAULT_EXCLUDED_FIELDS)
        )
        self.max_limit = max_limit

    def validate(
        self,
        collection: str,
        pipeline: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Validate collection and pipeline, injecting sensitive-field $unset and final $limit."""
        if not isinstance(collection, str) or not collection.strip():
            raise QueryValidationError("Collection name must be a non-empty string.")

        if collection.startswith("system."):
            raise QueryValidationError(f"Access to system collection '{collection}' is forbidden.")

        if (
            self.allowed_collections is not None
            and collection not in self.allowed_collections
        ):
            raise QueryValidationError(f"Collection '{collection}' is not in the allowlist.")

        if not isinstance(pipeline, list) or not pipeline:
            raise QueryValidationError("Pipeline must be a non-empty list of stage objects.")

        sanitized = self._validate_stages(pipeline)
        if not sanitized or "$limit" not in sanitized[-1]:
            sanitized.append({"$limit": self.max_limit})

        if self.excluded_fields:
            unset_stage = {"$unset": sorted(self.excluded_fields)}
            return [unset_stage, *sanitized]
        return sanitized

    def _validate_stages(self, pipeline: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Validate a list of aggregation stages recursively."""
        sanitized: list[dict[str, Any]] = []
        for stage in pipeline:
            if not isinstance(stage, dict) or len(stage) != 1:
                raise QueryValidationError("Each pipeline stage must be a single-key dictionary.")

            stage_name, stage_body = next(iter(stage.items()))
            if stage_name not in ALLOWED_STAGES:
                raise QueryValidationError(f"Pipeline stage '{stage_name}' is not allowed.")

            self._scan_value(stage_body)

            if stage_name == "$lookup":
                if not isinstance(stage_body, dict):
                    raise QueryValidationError("$lookup stage must be a dictionary.")
                target_col = stage_body.get("from")
                if not isinstance(target_col, str) or not target_col.strip():
                    raise QueryValidationError("$lookup 'from' must be a non-empty collection name.")
                if target_col.startswith("system."):
                    raise QueryValidationError(
                        f"Access to system collection '{target_col}' is forbidden."
                    )
                if (
                    self.allowed_collections is not None
                    and target_col not in self.allowed_collections
                ):
                    raise QueryValidationError(
                        f"Collection '{target_col}' is not in the allowlist."
                    )
                lookup_body = dict(stage_body)
                sub_pipeline = lookup_body.get("pipeline")
                if sub_pipeline is not None:
                    if not isinstance(sub_pipeline, list):
                        raise QueryValidationError("$lookup 'pipeline' must be a list of stages.")
                    validated_sub = self._validate_stages(sub_pipeline)
                else:
                    validated_sub = []
                if self.excluded_fields:
                    validated_sub = [{"$unset": sorted(self.excluded_fields)}, *validated_sub]
                if validated_sub:
                    lookup_body["pipeline"] = validated_sub
                sanitized.append({"$lookup": lookup_body})
                continue

            if stage_name == "$limit":
                if not isinstance(stage_body, int) or isinstance(stage_body, bool) or stage_body <= 0:
                    raise QueryValidationError("$limit must be a positive integer.")
                sanitized.append({"$limit": min(stage_body, self.max_limit)})
            else:
                sanitized.append({stage_name: stage_body})

        return sanitized

    def _scan_value(self, value: Any) -> None:
        """Recursively reject disallowed operators and excluded sensitive fields."""
        if isinstance(value, dict):
            for key, sub_value in value.items():
                if key in DISALLOWED_OPERATORS:
                    raise QueryValidationError(f"Operator '{key}' is not allowed.")
                field_parts = key.lstrip("$").split(".")
                if any(part in self.excluded_fields for part in field_parts):
                    raise QueryValidationError(f"Access to sensitive field '{key}' is forbidden.")
                self._scan_value(sub_value)
        elif isinstance(value, list):
            for item in value:
                self._scan_value(item)
        elif isinstance(value, str) and value.startswith("$"):
            field_parts = value[1:].split(".")
            if any(part in self.excluded_fields for part in field_parts):
                raise QueryValidationError(f"Access to sensitive field '{value}' is forbidden.")
