"""Endpoint for viewing the latest automated query test suite results."""

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import get_current_user
from app.core.security import AuthenticatedUser

router = APIRouter(prefix="/test-runs", tags=["test-runs"])

DEFAULT_REPORT_PATH = Path(__file__).resolve().parent.parent.parent.parent / "logs" / "query_suite_report.json"


def load_latest_test_run(report_path: Path = DEFAULT_REPORT_PATH) -> dict[str, Any]:
    """Load the latest query suite JSON report from disk."""
    if not report_path.exists():
        return {"run_at": None, "total": 0, "passed": 0, "results": []}

    raw = json.loads(report_path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        passed = sum(1 for item in raw if item.get("passed"))
        return {"run_at": None, "total": len(raw), "passed": passed, "results": raw}
    return {
        "run_at": raw.get("run_at"),
        "total": raw.get("total", len(raw.get("results", []))),
        "passed": raw.get("passed", 0),
        "results": raw.get("results", []),
    }


@router.get("/latest")
def get_latest_test_run(
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Return the latest automated query suite run (Super Admin only)."""
    if not user.access.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Test results are restricted to Super Admin.",
        )
    return load_latest_test_run()
