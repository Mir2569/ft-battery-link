"""設定の保存・読み出し（秘密を含めない）。

保存先: Windows の %APPDATA%/FTBatteryLink/settings.json
個人のIP・パスはコードとリポジトリに固定しない。ユーザーのローカル設定のみ。

型検証は厳格に行う（bool は int のサブクラスだが int 扱いとして拒否する）。
不正型は既定値へ正規化する。保存は os.replace でアトミックに行う。
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field, asdict, fields
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

APP_DIR_NAME = "FTBatteryLink"

# Baballonia 設定ファイル（LocalSettings.json）の位置。空なら既定位置
# （%APPDATA%/ProjectBabble/ApplicationData/LocalSettings.json）を使う。
# 架空の /face HTTP エンドポイント要求は廃止済み。

# XSOverlay 公式 WebSocket（2026-12-17 確認: overview ページ）
DEFAULT_XSOVERLAY_WS_URL = "ws://localhost:42070/?client=FTBatteryLink"

# 手首の電池一覧へのカスタム追加は公式APIで確認できていないため既定無効（保留）
WRIST_BATTERY_API_AVAILABLE = False

VALID_THEMES = ("system", "dark", "light")


def _is_loopback_ws_url(url: object) -> bool:
    """ws:// スキームかつループバックホストのみ受理（外部送信防止）。

    localhost / 127.0.0.1 / ::1 のみ。ユーザー情報・範囲外ポート・フラグメント・制御文字は拒否。
    """
    if not isinstance(url, str):
        return False
    if url != url.strip() or any(ord(c) < 32 or ord(c) == 127 for c in url):
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme != "ws":
        return False
    if parts.username is not None or parts.password is not None:
        return False
    if parts.fragment:
        return False
    if parts.hostname not in ("localhost", "127.0.0.1", "::1"):
        return False
    try:
        port = parts.port
    except ValueError:
        return False
    if port is not None and not (1 <= port <= 65535):
        return False
    return True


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
    auto_start_minimized: bool = False  # 自動起動時に最小化状態（タスクトレイのみ）で起動
    local_http_enabled: bool = False  # 互換ローカルHTTP提供（127.0.0.1:42137・既定OFF）
    fw_registry_path: str = ""  # 空なら同梱レジストリを使用
    theme: str = "system"  # "system" | "dark" | "light"

    def validated(self) -> "Settings":
        """型不正・許容範囲外の値を既定値へ正規化する。"""
        s = {f.name: getattr(self, f.name) for f in fields(self)}
        d = Settings()
        # bool は int のサブクラスなので int を要求する箇所では明示的に拒否する
        def strict_int(v, lo, hi) -> bool:
            return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi

        if s["language"] not in ("ja", "en"):
            s["language"] = d.language
        if s["theme"] not in VALID_THEMES:
            s["theme"] = d.theme
        for key in ("device_host", "baballonia_settings_path", "fw_registry_path"):
            if not isinstance(s[key], str):
                s[key] = getattr(d, key)
        for key in (
            "use_baballonia_detection",
            "wrist_battery_display",
            "fw_auto_check",
            "auto_start",
            "auto_start_minimized",
            "local_http_enabled",
        ):
            if not isinstance(s[key], bool):
                s[key] = getattr(d, key)
        if not strict_int(s["device_port"], 1, 65535):
            s["device_port"] = d.device_port
        if isinstance(s["thresholds"], (list, tuple)):
            ts = [
                t for t in s["thresholds"]
                if isinstance(t, int) and not isinstance(t, bool) and 0 <= t < 100
            ]
            # 重複排除し降順に正規化（通知の発火順序を決める）
            s["thresholds"] = sorted(set(ts), reverse=True)
        else:
            s["thresholds"] = list(d.thresholds)
        if not s["thresholds"]:
            s["thresholds"] = list(d.thresholds)
        if not strict_int(s["reenable_at"], 1, 100):
            s["reenable_at"] = d.reenable_at
        # 閾値と再有効化値の整合: 再有効化値は最高閾値より大でなければ
        # 発火済みの上位閾値が二度と再有効化できない。違反は max+1（上限100）へ修正。
        if s["reenable_at"] <= max(s["thresholds"]):
            s["reenable_at"] = min(max(s["thresholds"]) + 1, 100)
        for key, lo in (
            ("fetch_interval_seconds", 5),
            ("display_interval_seconds", 5),
            ("expire_seconds", 30),
            ("fw_check_interval_hours", 1),
        ):
            if not strict_int(s[key], lo, 24 * 365):
                s[key] = getattr(d, key)
        if not _is_loopback_ws_url(s["xsoverlay_ws_url"]):
            s["xsoverlay_ws_url"] = d.xsoverlay_ws_url
        return Settings(**s)


def settings_path() -> Path:
    base = os.environ.get("APPDATA")
    if not base:
        base = os.path.expanduser("~")
    return Path(base) / APP_DIR_NAME / "settings.json"


def parse_settings(data: dict) -> Settings:
    known = {k: v for k, v in data.items() if k in Settings.__dataclass_fields__}
    return Settings(**known).validated()


def load_settings(path: Path | None = None) -> Settings:
    path = path or settings_path()
    if not path.exists():
        return Settings()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return Settings()
    if not isinstance(data, dict):
        return Settings()
    try:
        return parse_settings(data)
    except (TypeError, ValueError, RecursionError):
        # 想定外の型で構築不能な場合も既定値へフォールバック（クラッシュしない）
        return Settings()


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as stream:
        tmp = Path(stream.name)
        stream.write(text)
    try:
        for attempt in range(3):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 2:
                    raise
                time.sleep(0.05)
    finally:
        tmp.unlink(missing_ok=True)


def save_settings(settings: Settings, path: Path | None = None) -> Path:
    path = path or settings_path()
    # 一時ファイルから os.replace でアトミック置換（途中破損防止）
    _atomic_write_text(
        path,
        json.dumps(asdict(settings.validated()), ensure_ascii=False, indent=2),
    )
    return path
