"""旧版の保存データを初回通常起動時に一度だけ取り込む。"""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import auto_start
from .config import DEFAULT_XSOVERLAY_WS_URL, parse_settings, settings_path
from .state import is_lan_ip_literal, state_path

LEGACY_URL = "ws://localhost:42070/?client=FTBatteryBridge"


def _read_legacy(source: Path) -> dict:
    data = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError
    if source.name == "settings.json":
        settings = parse_settings(data)
        settings.auto_start = False
        if settings.xsoverlay_ws_url == LEGACY_URL:
            settings.xsoverlay_ws_url = DEFAULT_XSOVERLAY_WS_URL
        return asdict(settings)

    ip = data.get("verified_ip")
    if not is_lan_ip_literal(ip):
        raise ValueError
    state = {"verified_ip": ip}
    if "verified_at" in data:
        datetime.fromisoformat(data["verified_at"])
        state["verified_at"] = data["verified_at"]
    return state


def _copy_missing(source: Path, target: Path) -> None:
    if target.exists():
        return
    try:
        data = _read_legacy(source)
    except FileNotFoundError:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    # 同一フォルダーで書き終えてから公開。Windows の rename は既存の宛先を置換しない。
    with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        # 新版セットアップで自動起動を選んだ場合だけ、旧版の最小化設定を反映する。
        if data.get("auto_start_minimized") and auto_start.registered_here():
            if not auto_start.registered_minimized() and not auto_start.enable(minimized=True):
                raise OSError
        temp.rename(target)
    finally:
        temp.unlink(missing_ok=True)


def migrate_legacy() -> bool:
    """失敗したファイルだけ次回再試行し、新版で保存済みの値を優先する。"""
    dest = settings_path().parent
    legacy = dest.parent / "FTBatteryBridge"
    marker = dest / ".migration-complete"
    try:
        if marker.exists():
            return True
        try:
            legacy.stat()
        except FileNotFoundError:
            return True
        success = True
        for target in (settings_path(), state_path()):
            try:
                _copy_missing(legacy / target.name, target)
            except (OSError, ValueError, TypeError, RecursionError, OverflowError):
                success = False
        if success:
            dest.mkdir(parents=True, exist_ok=True)
            marker.touch()
        return success
    except OSError:
        return False
