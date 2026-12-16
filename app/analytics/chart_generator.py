"""Generates chart-ready JSON datasets for the React dashboard."""

from typing import Any

SUPPORTED_CHART_TYPES = frozenset({"bar", "line", "pie"})


class ChartGenerator:
    """Transforms tabular MongoDB results into frontend chart payloads."""

    def generate_chart(
        self,
        records: list[dict[str, Any]],
        chart_type: str = "bar",
        label_field: str | None = None,
        value_field: str | None = None,
        title: str | None = None,
    ) -> dict[str, Any] | None:
        """Build a chart payload or return None if the data is not chartable."""
        if not records or len(records) < 2:
            return None

        normalized_type = chart_type.lower().strip()
        if normalized_type not in SUPPORTED_CHART_TYPES:
            raise ValueError(
                f"Unsupported chart_type '{chart_type}'. "
                f"Expected one of: {', '.join(sorted(SUPPORTED_CHART_TYPES))}."
            )

        resolved_label = label_field or self._detect_label_field(records)
        resolved_value = value_field or self._detect_value_field(records, exclude=resolved_label)

        if not resolved_label or not resolved_value:
            return None

        labels: list[str] = []
        values: list[float | int] = []

        for record in records:
            val = record.get(resolved_value)
            if not isinstance(val, (int, float)) or isinstance(val, bool):
                continue
            raw_label = record.get(resolved_label)
            labels.append("Unknown" if raw_label is None else str(raw_label))
            values.append(val)

        if not values:
            return None

        return {
            "type": normalized_type,
            "title": title or f"{resolved_value} by {resolved_label}",
            "labels": labels,
            "datasets": [
                {
                    "label": resolved_value,
                    "data": values,
                }
            ],
        }

    @staticmethod
    def _detect_label_field(records: list[dict[str, Any]]) -> str | None:
        """Pick the first non-numeric field (preferring _id, name, title, date) for labels."""
        preferred = ("name", "title", "status", "category", "date", "_id")
        all_keys: list[str] = []
        for rec in records:
            for key in rec.keys():
                if key not in all_keys:
                    all_keys.append(key)

        for key in preferred:
            if key in all_keys:
                return key

        for key in all_keys:
            sample = next((r.get(key) for r in records if r.get(key) is not None), None)
            if isinstance(sample, str):
                return key
        return all_keys[0] if all_keys else None

    @staticmethod
    def _detect_value_field(
        records: list[dict[str, Any]],
        exclude: str | None = None,
    ) -> str | None:
        """Pick the first numeric (non-boolean) field for chart values."""
        for rec in records:
            for key, val in rec.items():
                if key == exclude or key in ("_id", "__v"):
                    continue
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    return key
        return None
