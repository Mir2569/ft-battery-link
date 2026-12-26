"""SteamVR (OpenVR) 仮想バッテリードライバー向け状態ブリッジおよび登録状態確認。

- 既存の BatteryMonitor / BatterySnapshot が取得済みの残量だけをローカル JSON 状態ファイル
  （既定: %LOCALAPPDATA%/FTBatteryLink/openvr_battery_state.json）へアトミックに書き出す。
- 本モジュール自身は機器への通信・/ota アクセス・外部ネットワーク通信を一切行わない。
- openvrpaths.vrpath の読み取り専用チェックで登録状態のみ確認する（登録・解除はインストーラーが実施）。
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from .engine import (
    STATE_EXPIRED,
    STATE_FAILED,
    STATE_OK,
    STATE_UNSET,
    BatterySnapshot,
)
from .soc import validate_soc

SCHEMA_VERSION = 1
DEFAULT_TTL_SECONDS = 75
APP_DIR_NAME = "FTBatteryLink"
STATE_FILE_NAME = "openvr_battery_state.json"
DRIVER_NAME = "ftbatterylink"

BRIDGE_STATUS_OK = "ok"
BRIDGE_STATUS_UNSET = "unset"
BRIDGE_STATUS_EXPIRED = "expired"
BRIDGE_STATUS_STOPPED = "stopped"


def default_state_file_path() -> Path:
    """OpenVR ドライバーと共有する既定の状態ファイルパスを返す。"""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return Path(base) / APP_DIR_NAME / STATE_FILE_NAME


def _atomic_write_json(path: Path, payload: dict) -> None:
    """一時ファイル経由で UTF-8 JSON をアトミック置換する（読み取り側の途中破損を防止）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
    fd, tmp_name = tempfile.mkstemp(prefix=".openvr_state_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fp:
            fp.write(text)
            fp.flush()
            os.fsync(fp.fileno())
        for attempt in range(3):
            try:
                os.replace(tmp_name, path)
                return
            except PermissionError:
                if attempt == 2:
                    raise
                time.sleep(0.03)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class OpenVRBatteryBridge:
    """既存の BatterySnapshot を OpenVR ドライバー向け状態ファイルへ反映するブリッジ。"""

    def __init__(
        self,
        path: Path | None = None,
        *,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
        enabled: bool = True,
        wall_clock_ms: Callable[[], int] | None = None,
        mono_clock: Callable[[], float] | None = None,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds は正の整数を指定してください")
        self._path = path or default_state_file_path()
        self._ttl_seconds = int(ttl_seconds)
        self._enabled = bool(enabled)
        self._closed = False
        self._wall_clock_ms = wall_clock_ms or (lambda: int(time.time() * 1000))
        self._mono_clock = mono_clock or time.monotonic
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        return self._path

    def _build_snapshot_payload(
        self,
        snapshot: BatterySnapshot,
        *,
        now_mono: float | None = None,
    ) -> dict:
        now_ms = int(self._wall_clock_ms())
        mono = self._mono_clock() if now_mono is None else float(now_mono)
        soc = validate_soc(snapshot.soc)

        if snapshot.state in (STATE_OK, STATE_FAILED) and soc is not None:
            # 取得周期内のキャッシュ再送 (STATE_OK) および一時失敗中の保持 (STATE_FAILED) の両方で、
            # 実際の最終取得成功時刻 (last_success) を基準にして 75 秒の失効期限が延びないようにする。
            status = BRIDGE_STATUS_OK
            elapsed_ms = 0
            if snapshot.last_success is not None:
                elapsed_ms = max(0, int((mono - snapshot.last_success) * 1000))
            updated_ms = now_ms - elapsed_ms
        elif snapshot.state == STATE_EXPIRED:
            status = BRIDGE_STATUS_EXPIRED
            soc = None
            updated_ms = now_ms
        else:
            status = BRIDGE_STATUS_UNSET
            soc = None
            updated_ms = now_ms

        return {
            "schema_version": SCHEMA_VERSION,
            "status": status,
            "soc": soc,
            "updated_at_epoch_ms": updated_ms,
            "ttl_seconds": self._ttl_seconds,
        }

    def _stopped_payload(self) -> dict:
        return {
            "schema_version": SCHEMA_VERSION,
            "status": BRIDGE_STATUS_STOPPED,
            "soc": None,
            "updated_at_epoch_ms": int(self._wall_clock_ms()),
            "ttl_seconds": self._ttl_seconds,
        }

    def publish_snapshot(
        self,
        snapshot: BatterySnapshot,
        *,
        now_mono: float | None = None,
    ) -> dict:
        """既存エンジンの BatterySnapshot を状態ファイルへ書き出す（追加通信なし）。

        無効化中または終了済みの場合は、遅延到着した取得結果を破棄して停止状態を保護する。
        """
        with self._lock:
            if self._closed or not self._enabled:
                return self._stopped_payload()
            payload = self._build_snapshot_payload(snapshot, now_mono=now_mono)
            try:
                _atomic_write_json(self._path, payload)
            except OSError:
                pass
            return payload

    def set_enabled(
        self,
        enabled: bool,
        snapshot: BatterySnapshot | None = None,
        *,
        now_mono: float | None = None,
        write_stopped: bool = True,
    ) -> dict | None:
        """公開可否と状態ファイル書き込みを同一ロック内で直列化して切り替える。"""
        with self._lock:
            if self._closed:
                return None
            self._enabled = bool(enabled)
            if not self._enabled:
                if not write_stopped:
                    return None
                payload = self._stopped_payload()
                try:
                    _atomic_write_json(self._path, payload)
                except OSError:
                    pass
                return payload
            if snapshot is None:
                return None
            payload = self._build_snapshot_payload(snapshot, now_mono=now_mono)
            try:
                _atomic_write_json(self._path, payload)
            except OSError:
                pass
            return payload

    def mark_stopped(self, *, permanent: bool = False) -> dict:
        """アプリ終了時・機能無効化時に停止状態を書き出し、以降の遅延公開を抑止する。"""
        with self._lock:
            self._enabled = False
            if permanent:
                self._closed = True
            payload = self._stopped_payload()
            try:
                _atomic_write_json(self._path, payload)
            except OSError:
                pass
            return payload


def openvrpaths_file() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return Path(base) / "openvr" / "openvrpaths.vrpath"


def _load_json_object(path: Path) -> dict | None:
    """JSON ファイルを読み取り、最上位がオブジェクト (dict) の場合のみ返す。"""
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def is_driver_registered(driver_name: str = DRIVER_NAME) -> bool:
    """openvrpaths.vrpath に指定ドライバーが登録され、実体ファイルも存在するか確認する。"""
    data = _load_json_object(openvrpaths_file())
    if data is None:
        return False
    drivers = data.get("external_drivers") or []
    if not isinstance(drivers, list):
        return False
    target = driver_name.lower()
    for entry in drivers:
        if not isinstance(entry, str) or not entry.strip():
            continue
        try:
            driver_dir = Path(os.path.normpath(entry.strip()))
            if driver_dir.name.lower() != target:
                continue
            if (driver_dir / "driver.vrdrivermanifest").is_file() and (
                driver_dir / "bin" / "win64" / f"driver_{target}.dll"
            ).is_file():
                return True
        except (OSError, ValueError):
            continue
    return False
