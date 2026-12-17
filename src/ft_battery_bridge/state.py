"""検証済み最終IPのローカルのみ記憶。

保存先: %APPDATA%/FTBatteryBridge/state.json（このPCのローカルのみ。
外部送信・同期しない）。reboot後も自動検出失敗時のフォールバックに使う。

保存・読出は IPv4 私用ネットワークリテラルのみ受理する（改ざん・破損
データでLAN外URLや意図しないホストが開かれる経路を塞ぐ）。
"""
from __future__ import annotations

import ipaddress
import json
import os
from datetime import datetime
from pathlib import Path

from .fetch import LAN_NETWORKS

APP_DIR_NAME = "FTBatteryBridge"


def state_path() -> Path:
    base = os.environ.get("APPDATA")
    if not base:
        base = os.path.expanduser("~")
    return Path(base) / APP_DIR_NAME / "state.json"


def is_lan_ip_literal(value: object) -> bool:
    """純粋な IPv4 リテラルで、私用LAN範囲内のみ True。"""
    if not isinstance(value, str):
        return False
    try:
        addr = ipaddress.IPv4Address(value)
    except ValueError:
        return False
    return any(addr in net for net in LAN_NETWORKS)


def load_verified_ip(path: Path | None = None) -> str | None:
    path = path or state_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    ip = data.get("verified_ip")
    # LAN内IPv4リテラルでなければ記憶として使わない（改ざん・破損対策）
    return ip if is_lan_ip_literal(ip) else None


def save_verified_ip(ip: str, path: Path | None = None) -> Path:
    if not is_lan_ip_literal(ip):
        raise ValueError("verified_ip は LAN内 IPv4 リテラルのみ保存")
    path = path or state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # 一時ファイルから os.replace でアトミック置換（途中破損防止）
    tmp = path.parent / f".{path.name}.tmp.{os.getpid()}"
    tmp.write_text(
        json.dumps(
            {"verified_ip": ip, "verified_at": datetime.now().isoformat(timespec="seconds")},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    os.replace(tmp, path)
    return path
