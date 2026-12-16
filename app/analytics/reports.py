"""Converts MongoDB query results into structured tables and analytical summaries."""

import json
from typing import Any

from app.llm.client import OllamaClient, OllamaClientError


class ReportGenerator:
    """Formats database records into tabular data, summary metrics, and explanations."""

    def __init__(self, llm_client: OllamaClient | None = None) -> None:
        self.llm_client = llm_client

    def build_table(self, records: list[dict[str, Any]]) -> dict[str, Any]:
        """Convert a list of records into ordered columns and row dictionaries."""
        if not records:
            return {"columns": [], "rows": []}

        columns: list[str] = []
        seen: set[str] = set()
        for record in records:
            for key in record.keys():
                if key not in seen:
                    seen.add(key)
                    columns.append(key)

        rows = [{col: record.get(col) for col in columns} for record in records]
        return {"columns": columns, "rows": rows}

    def compute_numeric_summary(
        self,
        records: list[dict[str, Any]],
        numeric_fields: list[str] | None = None,
    ) -> dict[str, dict[str, float | int]]:
        """Compute count, sum, avg, min, and max for numeric fields, ignoring missing values."""
        if not records:
            return {}

        candidate_fields = numeric_fields or self._detect_numeric_fields(records)
        summary: dict[str, dict[str, float | int]] = {}

        for field in candidate_fields:
            values = [
                float(rec[field])
                for rec in records
                if isinstance(rec.get(field), (int, float))
                and not isinstance(rec.get(field), bool)
            ]
            if not values:
                continue
            total = sum(values)
            summary[field] = {
                "count": len(values),
                "sum": round(total, 4),
                "avg": round(total / len(values), 4),
                "min": min(values),
                "max": max(values),
            }

        return summary

    def generate_report(
        self,
        question: str,
        records: list[dict[str, Any]],
        explain: bool = False,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Build a structured analytical report and optional natural-language summary."""
        table = self.build_table(records)
        metrics = self.compute_numeric_summary(records)

        summary_text = ""
        if not records:
            summary_text = "No matching records were found."
        elif explain and self.llm_client is not None:
            summary_text = self._explain_results(question, records, metrics, model=model)

        return {
            "row_count": len(records),
            "table": table,
            "metrics": metrics,
            "summary_text": summary_text,
        }

    def _explain_results(
        self,
        question: str,
        records: list[dict[str, Any]],
        metrics: dict[str, dict[str, float | int]],
        model: str | None = None,
    ) -> str:
        """Ask the local LLM to write a concise explanation of the query results."""
        sample = records[:20]
        prompt = (
            f"User question: {question}\n\n"
            f"Computed metrics: {json.dumps(metrics)}\n\n"
            f"Sample records ({len(sample)} of {len(records)}):\n"
            f"{json.dumps(sample, default=str)}"
        )
        try:
            kwargs: dict[str, Any] = {"model": model, "temperature": 0.2}
            if isinstance(self.llm_client, OllamaClient):
                kwargs["think"] = False
            return self.llm_client.chat(
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a business analytics assistant. Summarize the provided "
                            "database results clearly and concisely using only the given numbers."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                **kwargs,
            ).strip()
        except OllamaClientError:
            return f"Retrieved {len(records)} record(s)."

    @staticmethod
    def _detect_numeric_fields(records: list[dict[str, Any]]) -> list[str]:
        """Find fields that contain numeric (non-boolean) values."""
        fields: list[str] = []
        seen: set[str] = set()
        for record in records:
            for key, value in record.items():
                if (
                    key not in seen
                    and isinstance(value, (int, float))
                    and not isinstance(value, bool)
                ):
                    seen.add(key)
                    fields.append(key)
        return fields
