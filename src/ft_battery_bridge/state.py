"""検証済み最終IPのローカルのみ記憶。

保存先: %APPDATA%/FTBatteryBridge/state.json（このPCのローカルのみ。
外部送信・同期しない）。reboot後も自動検出失敗時のフォールバックに使う。
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

APP_DIR_NAME = "FTBatteryBridge"


def state_path() -> Path:
    base = os.environ.get("APPDATA")
    if not base:
        base = os.path.expanduser("~")
    return Path(base) / APP_DIR_NAME / "state.json"


def load_verified_ip(path: Path | None = None) -> str | None:
    path = path or state_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    ip = data.get("verified_ip")
    return ip if isinstance(ip, str) and ip else None


def save_verified_ip(ip: str, path: Path | None = None) -> Path:
    path = path or state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {"verified_ip": ip, "verified_at": datetime.now().isoformat(timespec="seconds")},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path
