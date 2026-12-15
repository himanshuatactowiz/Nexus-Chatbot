"""Tests for date-wise structured chat logging in logs/."""

from datetime import datetime
import json

from app.core.logging import configure_logging, log_chat_event
from app.orchestration.agent import OrchestrationAgent


class FakeLLM:
    model = "fake-model"

    def chat(self, messages, model=None, temperature=None):
        return "Hello from FakeLLM."


def test_log_chat_event_writes_date_wise_jsonl(tmp_path):
    today = datetime.now().astimezone().strftime("%Y-%m-%d")
    log_path = log_chat_event({"user_id": "u1", "question": "Hi"}, logs_dir=tmp_path)

    assert log_path.name == f"chats_{today}.jsonl"
    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert "timestamp" in entry
    assert entry["timestamp"].startswith(today)
    assert entry["user_id"] == "u1"
    assert entry["question"] == "Hi"


def test_orchestration_agent_logs_every_step_to_daily_file(tmp_path):
    configure_logging(logs_dir=tmp_path)
    agent = OrchestrationAgent(llm_client=FakeLLM(), logs_dir=tmp_path)

    res = agent.handle_message(user_id="alice", question="Hello Nexus")
    assert res["answer"] == "Hello from FakeLLM."

    today = datetime.now().astimezone().strftime("%Y-%m-%d")
    chat_file = tmp_path / f"chats_{today}.jsonl"
    app_file = tmp_path / f"app_{today}.log"

    assert chat_file.exists()
    assert app_file.exists()

    entry = json.loads(chat_file.read_text(encoding="utf-8").strip().splitlines()[-1])
    assert entry["user_id"] == "alice"
    assert entry["conversation_id"] == res["conversation_id"]
    assert entry["category"] == "general"
    assert entry["status"] == "ok"
    assert entry["duration_ms"] >= 0
    step_names = [s["step"] for s in entry["steps"]]
    assert step_names == ["conversation", "route", "llm_chat", "memory_summarize"]
