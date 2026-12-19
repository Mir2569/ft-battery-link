"""FT Battery Link - OpenVR 仮想バッテリードライバー向け最小 PoC 状態ブリッジ。

既存の BatteryMonitor / BatterySnapshot が取得済みの残量だけをローカル JSON 状態ファイルへ
アトミックに書き出し、OpenVR ドライバーへ受け渡す最小 PoC。
本モジュール自体は機器への通信や通知送信を一切行わない。

状態ファイルスキーマ（フラット JSON・UTF-8・改行なし/あり両対応）:
{
  "schema_version": 1,
  "status": "ok" | "unset" | "expired" | "stopped",
  "soc": 0..100 | null,
  "updated_at_epoch_ms": <int UTC epoch ms>,
  "ttl_seconds": <int, 既定 75>
}
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ft_battery_link.engine import (
    STATE_EXPIRED,
    STATE_FAILED,
    STATE_OK,
    STATE_UNSET,
    BatteryMonitor,
    BatterySnapshot,
)
from ft_battery_link.soc import validate_soc

SCHEMA_VERSION = 1
DEFAULT_TTL_SECONDS = 75
MAX_FUTURE_SKEW_MS = 60_000
APP_DIR_NAME = "FTBatteryLink"
STATE_FILE_NAME = "openvr_battery_state.json"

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
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


@dataclass(frozen=True)
class EffectiveDriverState:
    """C++ OpenVR ドライバー側が算出する有効状態（参照実装用）。"""

    connected: bool
    battery_fraction: float | None  # 0.0..1.0（無効時は None）
    soc_percent: int | None         # 0..100（無効時は None）
    reason: str


class OpenVRBatteryStateBridge:
    """既存の BatterySnapshot を OpenVR ドライバー向け状態ファイルへ反映する最小 PoC。"""

    def __init__(
        self,
        path: Path | None = None,
        *,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
        wall_clock_ms: Callable[[], int] | None = None,
        mono_clock: Callable[[], float] | None = None,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds は正の整数を指定してください")
        self._path = path or default_state_file_path()
        self._ttl_seconds = int(ttl_seconds)
        self._wall_clock_ms = wall_clock_ms or (lambda: int(time.time() * 1000))
        self._mono_clock = mono_clock or time.monotonic

    @property
    def path(self) -> Path:
        return self._path

    def publish_snapshot(
        self,
        snapshot: BatterySnapshot,
        *,
        now_mono: float | None = None,
    ) -> dict:
        """既存エンジンの BatterySnapshot を状態ファイルへ書き出す（追加通信なし）。"""
        now_ms = int(self._wall_clock_ms())
        mono = self._mono_clock() if now_mono is None else float(now_mono)
        soc = validate_soc(snapshot.soc)

        if snapshot.state in (STATE_OK, STATE_FAILED) and soc is not None:
            # 取得周期内のキャッシュ再送 (STATE_OK) および一時失敗中の保持 (STATE_FAILED) の両方で、
            # 実際の最終取得成功時刻 (last_success) から経過時間を引いて失効期限を維持する。
            status = BRIDGE_STATUS_OK
            elapsed_ms = 0
            if snapshot.last_success is not None:
                elapsed_ms = max(0, int((mono - snapshot.last_success) * 1000))
            updated_ms = now_ms - elapsed_ms
        elif snapshot.state == STATE_EXPIRED:
            status = BRIDGE_STATUS_EXPIRED
            soc = None
            updated_ms = now_ms
        elif snapshot.state == STATE_UNSET:
            status = BRIDGE_STATUS_UNSET
            soc = None
            updated_ms = now_ms
        else:
            status = BRIDGE_STATUS_UNSET
            soc = None
            updated_ms = now_ms

        payload = {
            "schema_version": SCHEMA_VERSION,
            "status": status,
            "soc": soc,
            "updated_at_epoch_ms": updated_ms,
            "ttl_seconds": self._ttl_seconds,
        }
        _atomic_write_json(self._path, payload)
        return payload

    def mark_stopped(self) -> dict:
        """アプリ終了時・機能無効化時に停止状態を書き出す。"""
        payload = {
            "schema_version": SCHEMA_VERSION,
            "status": BRIDGE_STATUS_STOPPED,
            "soc": None,
            "updated_at_epoch_ms": int(self._wall_clock_ms()),
            "ttl_seconds": self._ttl_seconds,
        }
        _atomic_write_json(self._path, payload)
        return payload


def evaluate_state_file(
    path: Path,
    *,
    now_epoch_ms: int | None = None,
    default_ttl_seconds: int = DEFAULT_TTL_SECONDS,
) -> EffectiveDriverState:
    """C++ ドライバー (driver_ftbatterylink.cpp) と同一仕様で状態ファイルを評価する参照実装。"""
    now_ms = int(time.time() * 1000) if now_epoch_ms is None else int(now_epoch_ms)
    try:
        raw = path.read_bytes()
    except OSError:
        return EffectiveDriverState(False, None, None, "file_missing")

    if not raw or len(raw) > 16384:
        return EffectiveDriverState(False, None, None, "file_invalid_size")

    def _no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
        obj: dict[str, object] = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError(f"duplicate key: {k}")
            obj[k] = v
        return obj

    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_no_duplicate_keys)
    except (UnicodeDecodeError, ValueError):
        return EffectiveDriverState(False, None, None, "json_invalid")

    if not isinstance(data, dict):
        return EffectiveDriverState(False, None, None, "json_not_object")

    if "schema_version" in data:
        sv = data["schema_version"]
        if isinstance(sv, bool) or not isinstance(sv, int) or sv != SCHEMA_VERSION:
            return EffectiveDriverState(False, None, None, "schema_invalid")

    status = data.get("status")
    if not isinstance(status, str):
        return EffectiveDriverState(False, None, None, "status_invalid")

    if "soc" not in data:
        return EffectiveDriverState(False, None, None, "soc_invalid")
    soc_raw = data.get("soc")
    if soc_raw is not None:
        if isinstance(soc_raw, bool) or not isinstance(soc_raw, int) or not (0 <= soc_raw <= 100):
            return EffectiveDriverState(False, None, None, "soc_invalid")

    updated_ms = data.get("updated_at_epoch_ms")
    if isinstance(updated_ms, bool) or not isinstance(updated_ms, int) or not 0 <= updated_ms < 2**63:
        return EffectiveDriverState(False, None, None, "timestamp_invalid")

    if "ttl_seconds" in data:
        ttl_raw = data["ttl_seconds"]
        if isinstance(ttl_raw, bool) or not isinstance(ttl_raw, int) or not 0 < ttl_raw <= (2**63 - 1) // 1000:
            return EffectiveDriverState(False, None, None, "ttl_invalid")
        ttl_seconds = ttl_raw
    else:
        ttl_seconds = default_ttl_seconds

    if status != BRIDGE_STATUS_OK or soc_raw is None:
        return EffectiveDriverState(False, None, None, f"inactive:{status}")

    age_ms = now_ms - updated_ms
    if age_ms < -MAX_FUTURE_SKEW_MS:
        return EffectiveDriverState(False, None, None, "future_timestamp")
    if age_ms > ttl_seconds * 1000:
        return EffectiveDriverState(False, None, None, "ttl_expired")

    return EffectiveDriverState(True, soc_raw / 100.0, soc_raw, "ok")


def run_synthetic_demo(output_path: Path) -> int:
    """合成データで 0%・100%・更新・未取得・失効・終了時を検証するデモ。"""
    now_mono = [0.0]
    now_wall_ms = [1_700_000_000_000]
    samples: list[bytes | None] = [
        None,  # 未取得
        b"<script>window.__SOC=100;window.__VER='1.0.5';window.__MDNS='nareface';</script>",
        b"<script>window.__SOC=42;window.__VER='1.0.5';window.__MDNS='nareface';</script>",
        b"<script>window.__SOC=0;window.__VER='1.0.5';window.__MDNS='nareface';</script>",
    ]
    call_idx = [0]

    def synthetic_fetch(_host: str, _port: int) -> tuple[bytes, str]:
        idx = min(call_idx[0], len(samples) - 1)
        call_idx[0] += 1
        payload = samples[idx]
        if payload is None:
            return b"<script>window.__MDNS='nareface';</script>", "192.0.2.10"
        return payload, "192.0.2.10"

    monitor = BatteryMonitor(
        host="192.0.2.10",
        fetch_fn=synthetic_fetch,
        clock=lambda: now_mono[0],
        mdns_resolve=lambda _name: "192.0.2.10",
    )
    bridge = OpenVRBatteryStateBridge(
        output_path,
        wall_clock_ms=lambda: now_wall_ms[0],
        mono_clock=lambda: now_mono[0],
    )

    steps = [
        ("1. 未取得 (マーカー欠落)", 0.0),
        ("2. 100% 取得", 30.0),
        ("3. 42% へ更新", 60.0),
        ("4. 0% 取得", 90.0),
    ]
    for label, t_sec in steps:
        now_mono[0] = t_sec
        now_wall_ms[0] = 1_700_000_000_000 + int(t_sec * 1000)
        snap = monitor.tick(t_sec)
        bridge.publish_snapshot(snap, now_mono=t_sec)
        eff = evaluate_state_file(output_path, now_epoch_ms=now_wall_ms[0])
        print(f"{label}: state={snap.state} soc={snap.soc} -> driver(connected={eff.connected}, frac={eff.battery_fraction}, reason={eff.reason})")

    # 5. 失効（80秒経過・再取得なし）
    now_mono[0] = 170.0
    now_wall_ms[0] = 1_700_000_000_000 + 170_000
    eff_exp = evaluate_state_file(output_path, now_epoch_ms=now_wall_ms[0])
    print(f"5. 失効 (TTL超過): driver(connected={eff_exp.connected}, frac={eff_exp.battery_fraction}, reason={eff_exp.reason})")

    # 6. 終了時
    bridge.mark_stopped()
    eff_stop = evaluate_state_file(output_path, now_epoch_ms=now_wall_ms[0])
    print(f"6. 終了時: driver(connected={eff_stop.connected}, frac={eff_stop.battery_fraction}, reason={eff_stop.reason})")
    print(f"機器へのフェッチ回数: {call_idx[0]} 回（ブリッジ書き出しによる追加通信: 0 回）")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="FT Battery Link OpenVR 状態ブリッジ最小 PoC")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="合成データで 0%/100%/更新/未取得/失効/終了時の一連の動作を確認する",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="状態 JSON の出力先（省略時は一時ファイルまたは既定パス）",
    )
    args = parser.parse_args()
    if args.demo:
        if args.output is not None:
            return run_synthetic_demo(args.output)
        with tempfile.TemporaryDirectory(prefix="ft_openvr_poc_") as tmpdir:
            return run_synthetic_demo(Path(tmpdir) / STATE_FILE_NAME)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
