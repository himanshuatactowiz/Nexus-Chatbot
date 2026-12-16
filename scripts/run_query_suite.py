"""Automated end-to-end query suite runner from a JSON test file."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.models.request import ChatRequest
from app.services.chat_service import ChatService

DEFAULT_SUITE_PATH = ROOT_DIR / "scripts" / "test_queries.json"
DEFAULT_REPORT_PATH = ROOT_DIR / "logs" / "query_suite_report.json"


def _evaluate_case(case: dict[str, Any], res: dict[str, Any]) -> list[str]:
    """Return a list of assertion failure reasons for a single query response."""
    failures: list[str] = []
    expected_cat = case.get("expected_category")
    if expected_cat and res.get("category") != expected_cat:
        failures.append(f"category={res.get('category')!r} (expected {expected_cat!r})")

    answer = res.get("answer") or ""
    if not answer.strip() or answer.startswith("Could not query the database:"):
        failures.append(f"error answer: {answer[:120]}")

    min_rows = case.get("min_rows")
    if min_rows is not None:
        data = res.get("data") or {}
        row_count = data.get("row_count")
        if row_count is None or row_count < min_rows:
            failures.append(f"row_count={row_count} (expected >= {min_rows})")

    lower_answer = answer.lower()
    for sub in case.get("expected_substrings") or []:
        if str(sub).lower() not in lower_answer:
            failures.append(f"missing {sub!r} in answer")

    return failures


def _ask_via_http(
    base_url: str,
    user_id: str,
    question: str,
    conversation_id: str | None,
) -> dict[str, Any]:
    """Send a chat request to a running FastAPI server."""
    payload: dict[str, Any] = {"message": question, "include_chart": True}
    if conversation_id:
        payload["conversation_id"] = conversation_id
    with httpx.Client(timeout=180.0) as client:
        resp = client.post(
            f"{base_url.rstrip('/')}/chat",
            headers={"X-User-Id": user_id},
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()


def run_suite(
    suite_path: Path,
    report_path: Path,
    base_url: str | None = None,
    only_id: str | None = None,
    user_id: str = "suite_user",
) -> int:
    """Execute all queries in suite_path, print results, and write JSON report."""
    cases: list[dict[str, Any]] = json.loads(suite_path.read_text(encoding="utf-8"))
    if only_id:
        cases = [c for c in cases if c.get("id") == only_id]
        if not cases:
            print(f"No test case found with id={only_id!r}", file=sys.stderr)
            return 1

    service = None if base_url else ChatService()
    conversations: dict[str, str] = {}
    results: list[dict[str, Any]] = []
    passed = 0

    try:
        print(f"Running {len(cases)} query test(s) via {'HTTP ' + base_url if base_url else 'ChatService'}...\n")
        for idx, case in enumerate(cases, 1):
            case_id = case.get("id", f"case_{idx}")
            question = case["question"]
            group = case.get("conversation_group")
            conv_id = conversations.get(group) if group else None

            t0 = time.perf_counter()
            try:
                if base_url:
                    res = _ask_via_http(base_url, user_id, question, conv_id)
                else:
                    res = service.ask(
                        user_id,
                        ChatRequest(
                            message=question,
                            conversation_id=conv_id,
                            include_chart=True,
                        ),
                    )
                if group and res.get("conversation_id"):
                    conversations[group] = res["conversation_id"]
                failures = _evaluate_case(case, res)
            except Exception as exc:
                res = {"category": None, "answer": str(exc), "data": None}
                failures = [f"exception: {exc}"]

            elapsed_s = round(time.perf_counter() - t0, 2)
            ok = len(failures) == 0
            if ok:
                passed += 1

            row_count = (res.get("data") or {}).get("row_count")
            status_tag = "PASS" if ok else "FAIL"
            print(
                f"[{status_tag}] {case_id:<28} cat={str(res.get('category')):<13} "
                f"rows={str(row_count):<5} {elapsed_s:>6.2f}s"
            )
            if not ok:
                print(f"       Reasons: {'; '.join(failures)}")
                print(f"       Answer : {(res.get('answer') or '')[:160]}")

            results.append({
                "id": case_id,
                "conversation_group": group,
                "question": question,
                "passed": ok,
                "failures": failures,
                "elapsed_s": elapsed_s,
                "category": res.get("category"),
                "row_count": row_count,
                "answer": res.get("answer"),
                "data": res.get("data"),
                "sources": res.get("sources") or [],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
    finally:
        if service is not None:
            service.close()

    report_payload = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "total": len(cases),
        "passed": passed,
        "results": results,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report_payload, indent=2), encoding="utf-8")
    print(f"\nSummary: {passed}/{len(cases)} passed. Report saved to {report_path}")
    return 0 if passed == len(cases) else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Run automated chatbot query test suite.")
    parser.add_argument("--file", type=Path, default=DEFAULT_SUITE_PATH, help="Path to JSON query suite.")
    parser.add_argument("--out", type=Path, default=DEFAULT_REPORT_PATH, help="Path to write JSON report.")
    parser.add_argument("--url", type=str, default=None, help="Optional running API base URL (e.g. http://127.0.0.1:8000).")
    parser.add_argument("--only", type=str, default=None, help="Run only the test case with this id.")
    args = parser.parse_args()
    sys.exit(run_suite(args.file, args.out, base_url=args.url, only_id=args.only))


if __name__ == "__main__":
    main()
