"""Inspects MongoDB collections and infers field schemas for safe query generation."""

from typing import Any

from pymongo.database import Database

DEFAULT_EXCLUDED_FIELDS = frozenset({
    "password",
    "password_hash",
    "originalPassword",
    "UserKey",
    "forgotPasswordOtp",
    "token",
    "secret",
})

_USER_REF_FIELDS = frozenset({
    "developers",
    "developerId",
    "teamLead",
    "bauPerson",
    "createdBy",
    "updatedBy",
    "deletedBy",
    "reportingTo",
    "departmentHead",
    "csdepartmentHead",
    "primaryprojectManager",
    "secondaryprojectManager",
    "csprojectManager",
    "projectManager",
    "projectTechManager",
    "projectCoordinator",
    "QaManager",
    "QATeamLead",
    "primaryQATeamLead",
    "secondaryQATeamLead",
    "primaryQaPerson",
    "secondaryQaPerson",
    "bde",
    "BusinessAnalyst",
    "userId",
    "assignedTo",
    "assignTo",
    "watchers",
    "cc",
    "ActionUserId",
    "actionBy",
    "performedBy",
    "submittedBy",
    "requestedBy",
    "triggeredBy",
    "uploadedBy",
    "approvedBy",
    "actionedBy",
    "actionOwner",
    "preventiveActionOwner",
})

_COLLECTION_REF_MAP = {
    "projectId": "projects",
    "project": "projects",
    "feedId": "feeds",
    "feedIds": "feeds",
    "feed": "feeds",
    "taskId": "tasks",
    "task": "tasks",
    "scheduledTaskId": "scheduledtasks",
    "roleId": "roles",
    "qaFileId": "qafiles",
    "qaFiles": "qafiles",
    "qaReportIds": "qareports",
    "clusterTrackerId": "clustertrackers",
    "dashboardCardId": "dashboardcards",
    "reportId": "qatoolreports",
    "uploadId": "qatooluploads",
    "ruleSetId": "qatoolrulesets",
}


class SchemaManager:
    """Discovers allowed collections and their field types from sample documents."""

    def __init__(
        self,
        db: Database,
        allowed_collections: set[str] | None = None,
        excluded_fields: set[str] | None = None,
    ) -> None:
        self.db = db
        self.allowed_collections = allowed_collections
        self.excluded_fields = (
            excluded_fields if excluded_fields is not None else set(DEFAULT_EXCLUDED_FIELDS)
        )

    def list_collections(self) -> list[str]:
        """Return sorted non-system collection names permitted by the allowlist."""
        names = [
            name
            for name in self.db.list_collection_names()
            if not name.startswith("system.")
        ]
        if self.allowed_collections is not None:
            names = [name for name in names if name in self.allowed_collections]
        return sorted(names)

    def get_collection_schema(
        self,
        collection_name: str,
        sample_size: int = 20,
    ) -> dict[str, list[str]]:
        """Infer field names and observed Python/BSON type names from sample documents."""
        if (
            self.allowed_collections is not None
            and collection_name not in self.allowed_collections
        ):
            raise ValueError(f"Collection '{collection_name}' is not in the allowlist.")

        field_types: dict[str, set[str]] = {}
        cursor = self.db[collection_name].find().limit(sample_size)

        for doc in cursor:
            self._collect_fields(doc, prefix="", field_types=field_types)

        return {field: sorted(types) for field, types in sorted(field_types.items())}

    def get_database_schema(
        self,
        sample_size: int = 20,
    ) -> dict[str, dict[str, list[str]]]:
        """Return inferred schemas for all permitted collections."""
        return {
            name: self.get_collection_schema(name, sample_size=sample_size)
            for name in self.list_collections()
        }

    def get_rich_collection_schema(
        self,
        collection_name: str,
        sample_size: int = 20,
        max_enum_values: int = 20,
    ) -> dict[str, Any]:
        """Return field types plus low-cardinality enum values and ObjectId reference hints."""
        base_schema = self.get_collection_schema(collection_name, sample_size=sample_size)
        available = set(self.list_collections())
        rich: dict[str, Any] = {}

        for field, types in base_schema.items():
            entry: dict[str, Any] = {"types": types}
            ref = self._infer_reference(field, types, available)
            if ref is not None:
                entry["ref"] = ref

            if (
                "." not in field
                and field != "_id"
                and any(t in ("str", "bool", "list[str]") for t in types)
            ):
                values = self._sample_distinct_values(
                    collection_name, field, max_values=max_enum_values
                )
                if values is not None:
                    entry["values"] = values

            rich[field] = entry

        return rich

    def _infer_reference(
        self,
        field: str,
        types: list[str],
        available_collections: set[str],
    ) -> str | None:
        """Infer target collection._id for ObjectId and list[ObjectId] fields."""
        if field == "_id" or not any("ObjectId" in t for t in types):
            return None
        leaf = field.rsplit(".", 1)[-1]
        if leaf in _USER_REF_FIELDS and "users" in available_collections:
            return "users._id"
        if leaf in _COLLECTION_REF_MAP and _COLLECTION_REF_MAP[leaf] in available_collections:
            return f"{_COLLECTION_REF_MAP[leaf]}._id"
        return None

    def _sample_distinct_values(
        self,
        collection_name: str,
        field: str,
        max_values: int = 20,
    ) -> list[Any] | None:
        """Return sorted distinct values if the field is low-cardinality and short."""
        try:
            raw = self.db[collection_name].distinct(field)
        except Exception:
            return None

        cleaned = [
            v for v in raw
            if isinstance(v, (str, bool)) and (not isinstance(v, str) or len(v) <= 60)
        ]
        if not cleaned or len(cleaned) > max_values:
            return None
        return sorted(cleaned, key=lambda v: str(v))

    def _collect_fields(
        self,
        doc: dict[str, Any],
        prefix: str,
        field_types: dict[str, set[str]],
    ) -> None:
        """Recursively record field paths and types while skipping excluded fields."""
        for key, value in doc.items():
            if key in self.excluded_fields:
                continue
            path = f"{prefix}.{key}" if prefix else key
            if isinstance(value, list):
                elem_types = {type(item).__name__ for item in value if item is not None}
                if elem_types:
                    type_name = f"list[{'|'.join(sorted(elem_types))}]"
                else:
                    type_name = "list"
            else:
                type_name = type(value).__name__
            field_types.setdefault(path, set()).add(type_name)
            if isinstance(value, dict):
                self._collect_fields(value, prefix=path, field_types=field_types)
