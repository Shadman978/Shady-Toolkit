"""Persistent preferences and download history for SHAD."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    "download_dir": "~/Downloads/SHAD",
    "audio_format": "best",
    "youtube_default": "ask",
}


def data_dir() -> Path:
    if os.name == "posix" and Path("~/Library").expanduser().exists():
        path = Path.home() / "Library" / "Application Support" / "SHAD"
    else:
        path = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "shad"
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_path() -> Path:
    return data_dir() / "settings.json"


def load_settings() -> dict[str, Any]:
    values = DEFAULTS.copy()
    try:
        saved = json.loads(settings_path().read_text(encoding="utf-8"))
        if isinstance(saved, dict):
            values.update({key: value for key, value in saved.items() if key in DEFAULTS})
    except (OSError, json.JSONDecodeError):
        pass
    return values


def save_settings(values: dict[str, Any]) -> None:
    merged = DEFAULTS | {key: value for key, value in values.items() if key in DEFAULTS}
    path = settings_path()
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def download_root() -> Path:
    return Path(str(load_settings()["download_dir"])).expanduser()


def history_path() -> Path:
    return data_dir() / "history.jsonl"


def record_download(
    url: str, site: str, status: str, mode: str, destination: str, playlist: bool = False
) -> None:
    row = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "url": url,
        "site": site,
        "status": status,
        "mode": mode,
        "playlist": playlist,
        "destination": destination,
    }
    with history_path().open("a", encoding="utf-8") as output:
        output.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_history(limit: int = 20) -> list[dict[str, str]]:
    try:
        lines = history_path().read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    rows: list[dict[str, str]] = []
    for line in lines:
        try:
            item = json.loads(line)
            if isinstance(item, dict):
                rows.append(item)
        except json.JSONDecodeError:
            continue
    return rows[-limit:][::-1]


def failed_history() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    try:
        lines = history_path().read_text(encoding="utf-8").splitlines()
    except OSError:
        return rows
    for line in lines:
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and row.get("status") == "failed":
            rows.append(row)
    return rows
