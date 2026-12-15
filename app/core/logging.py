"""Central logging and date-wise structured chat audit logging."""

from datetime import datetime
import json
import logging
from pathlib import Path
from typing import Any

from app.core.config import BASE_DIR, settings

DEFAULT_LOGS_DIR = BASE_DIR / "logs"


def configure_logging(logs_dir: Path | str | None = None) -> None:
    """Configure root logger to write to console and a daily app log file."""
    target_dir = Path(logs_dir) if logs_dir else DEFAULT_LOGS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    today = datetime.now().astimezone().strftime("%Y-%m-%d")
    app_log_path = target_dir / f"app_{today}.log"

    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")

    root = logging.getLogger()
    root.setLevel(level)

    if not root.handlers:
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        root.addHandler(console_handler)

    existing_files = {
        getattr(h, "baseFilename", None)
        for h in root.handlers
        if isinstance(h, logging.FileHandler)
    }
    resolved_path = str(app_log_path.resolve())
    if resolved_path not in existing_files:
        file_handler = logging.FileHandler(app_log_path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)


def log_chat_event(
    event: dict[str, Any],
    logs_dir: Path | str | None = None,
) -> Path:
    """Append a structured chat trace event to today's date-wise JSONL file."""
    target_dir = Path(logs_dir) if logs_dir else DEFAULT_LOGS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now().astimezone()
    chat_log_path = target_dir / f"chats_{now.strftime('%Y-%m-%d')}.jsonl"

    record = {
        "timestamp": now.isoformat(),
        **event,
    }
    with chat_log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    return chat_log_path
