"""設定の保存・読み出し（秘密を含めない）。

保存先: Windows の %APPDATA%/FTBatteryBridge/settings.json
個人のIP・パスはコードとリポジトリに固定しない。ユーザーのローカル設定のみ。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path

APP_DIR_NAME = "FTBatteryBridge"

# Baballonia 設定ファイル（LocalSettings.json）の位置。空なら既定位置
# （%APPDATA%/ProjectBabble/ApplicationData/LocalSettings.json）を使う。
# 架空の /face HTTP エンドポイント要求は廃止済み。

# XSOverlay 公式 WebSocket（2026-12-17 確認: overview ページ）
DEFAULT_XSOVERLAY_WS_URL = "ws://localhost:42070/?client=FTBatteryBridge"

# 手首の電池一覧へのカスタム追加は公式APIで確認できていないため既定無効（保留）
WRIST_BATTERY_API_AVAILABLE = False


@dataclass
class Settings:
    language: str = "ja"  # "ja" | "en"
    device_host: str = ""  # 手動指定のLAN内IPまたはホスト名
    device_port: int = 80
    use_baballonia_detection: bool = True
    baballonia_settings_path: str = ""  # 空なら既定位置（アプリの標準保存場所）
    thresholds: list[int] = field(default_factory=lambda: [20, 10, 5])
    reenable_at: int = 25
    fetch_interval_seconds: int = 30
    display_interval_seconds: int = 15
    expire_seconds: int = 75
    xsoverlay_ws_url: str = DEFAULT_XSOVERLAY_WS_URL
    wrist_battery_display: bool = False  # 公式API未確認のため保留
    fw_auto_check: bool = False  # 任意の24時間ごと確認（既定OFF）
    fw_check_interval_hours: int = 24
    auto_start: bool = False  # 任意の自動起動（ユーザーが明示的にONにしたときのみHKCU実行）
    fw_registry_path: str = ""  # 空なら同梱レジストリを使用

    def validated(self) -> "Settings":
        """許容範囲外の値を既定値へ正規化する。"""
        s = asdict(self)
        if s["language"] not in ("ja", "en"):
            s["language"] = "ja"
        if not isinstance(s["device_port"], int) or not (1 <= s["device_port"] <= 65535):
            s["device_port"] = 80
        s["thresholds"] = [
            t for t in s["thresholds"] if isinstance(t, int) and 0 <= t <= 100
        ]
        if not s["thresholds"]:
            s["thresholds"] = [20, 10, 5]
        if not isinstance(s["reenable_at"], int) or not (1 <= s["reenable_at"] <= 100):
            s["reenable_at"] = 25
        defaults = Settings()
        for key, lo in (
            ("fetch_interval_seconds", 5),
            ("display_interval_seconds", 5),
            ("expire_seconds", 30),
            ("fw_check_interval_hours", 1),
        ):
            if not isinstance(s[key], int) or s[key] < lo:
                s[key] = getattr(defaults, key)
        return Settings(**s)


def settings_path() -> Path:
    base = os.environ.get("APPDATA")
    if not base:
        base = os.path.expanduser("~")
    return Path(base) / APP_DIR_NAME / "settings.json"


def load_settings(path: Path | None = None) -> Settings:
    path = path or settings_path()
    if not path.exists():
        return Settings()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return Settings()
    if not isinstance(data, dict):
        return Settings()
    known = {k: v for k, v in data.items() if k in Settings().__dict__}
    return Settings(**known).validated()


def save_settings(settings: Settings, path: Path | None = None) -> Path:
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(asdict(settings.validated()), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path
