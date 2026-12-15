"""Inspects MongoDB collections and infers field schemas for safe query generation."""

from typing import Any

from pymongo.database import Database

DEFAULT_EXCLUDED_FIELDS = frozenset({"password", "password_hash", "token", "secret"})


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
            type_name = type(value).__name__
            field_types.setdefault(path, set()).add(type_name)
            if isinstance(value, dict):
                self._collect_fields(value, prefix=path, field_types=field_types)
