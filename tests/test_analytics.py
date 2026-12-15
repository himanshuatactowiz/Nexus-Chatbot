"""Tests for ReportGenerator and ChartGenerator."""

import pytest

from app.analytics.chart_generator import ChartGenerator
from app.analytics.reports import ReportGenerator


def test_report_generator_handles_missing_and_boolean_values():
    records = [
        {"_id": "Active", "count": 10, "flag": True},
        {"_id": "Closed", "count": 20, "flag": False},
        {"_id": "Hold", "count": None},
    ]
    rg = ReportGenerator()
    report = rg.generate_report("Count by status", records)

    assert report["row_count"] == 3
    assert report["table"]["columns"] == ["_id", "count", "flag"]
    assert "flag" not in report["metrics"]
    assert report["metrics"]["count"] == {
        "count": 2,
        "sum": 30.0,
        "avg": 15.0,
        "min": 10.0,
        "max": 20.0,
    }


def test_chart_generator_builds_bar_chart_and_validates_type():
    records = [
        {"_id": "Active", "count": 10},
        {"_id": None, "count": 5},
    ]
    cg = ChartGenerator()
    chart = cg.generate_chart(records, chart_type="bar")

    assert chart == {
        "type": "bar",
        "title": "count by _id",
        "labels": ["Active", "Unknown"],
        "datasets": [{"label": "count", "data": [10, 5]}],
    }

    with pytest.raises(ValueError):
        cg.generate_chart(records, chart_type="scatter")
