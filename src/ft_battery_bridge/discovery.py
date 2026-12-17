"""接続先自動検出（Baballonia の LocalSettings.json）。

架空の HTTP /face JSON 要求は廃止した（一次資料で存在を確認できない）。
主経路はユーザーPC上の Baballonia 設定ファイル LocalSettings.json の
LastOpenedFaceCamera（値は "http://<host>/face" 形式のカメラURL）から
ホストのみ抽出する。設定全文・映像・認証情報は取得保存しない
（上限付きでJSONを解析し、生値をログに出さない）。

検出失敗・ファイル不在・形式不明は None を返す。消失と断定しない。
LAN外に解決されるホストは拒否する。
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from .fetch import resolve_lan_ip

# 設定ファイルの読み取り上限（極端に大きいファイルを読まない）
MAX_SETTINGS_BYTES = 1024 * 1024

# Baballonia の設定ファイル既定位置（アプリ既定の保存場所。個人のパスではない）
def default_settings_path() -> Path:
    base = os.environ.get("APPDATA")
    if not base:
        base = os.path.expanduser("~")
    return Path(base) / "ProjectBabble" / "ApplicationData" / "LocalSettings.json"


# Windows ドライブパス（C:\ c:\ D:\ など全ドライブレター）は接続先として拒否
_DEVICE_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")

# ホスト文字 whitelist: 英数字・ドット・ハイフン。
# 空白（"USB Camera 2"）、@（user@host）、コロン2個以上は通過しない
_HOST_RE = re.compile(r"(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                      r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*")


class DiscoveryError(Exception):
    """検出失敗（応答形式不明・LAN外など）。"""


def parse_host(value: str) -> str | None:
    """「192.168.0.7」「192.168.0.7:80」「http://host/face」からホスト部分を取り出す。

    厳格化: URLのユーザー情報（user:pass@、空の user@ も）は拒否、
    ポートは1〜65535のみ、Windowsデバイスパス・ローカルパスは拒否、
    スキームは http のみ受理、ホストは文字 whitelist で検証する。
    """
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value:
        return None
    # UNC/デバイスパス（\\?\...）と全ドライブレターを拒否
    if value.startswith("\\") or _DEVICE_PATH_RE.match(value):
        return None
    if "://" in value:
        try:
            parts = urlsplit(value)
        except ValueError:
            return None
        if parts.scheme != "http":
            return None
        # 空のユーザー情報（http://@host/）も is not None で拒否
        if parts.username is not None or parts.password is not None:
            return None  # 認証情報入りURLは拒否
        try:
            port = parts.port
        except ValueError:
            return None  # 範囲外ポート（65536等）は urlsplit が例外を出す
        if port is not None and not (1 <= port <= 65535):
            return None
        host = parts.hostname
        if not host or not _HOST_RE.fullmatch(host):
            return None
        return host
    head = value.split("/")[0]
    # "host:80:80" 等のコロン2個以上は形式不明として拒否
    if head.count(":") > 1:
        return None
    host, _, port = head.partition(":")
    if ":" in head and (not port.isascii() or len(port) > 5 or not port.isdigit() or not (1 <= int(port) <= 65535)):
        return None
    if not _HOST_RE.fullmatch(host):
        return None
    return host or None


def host_from_settings(path: Path) -> str | None:
    """LocalSettings.json から LastOpenedFaceCamera の値だけを取り出しホストを返す。

    失敗（不在・破損・キー欠落・空値・別形式）は None。値の生文字列は返さない。
    JSON のスラッシュエスケープ（http:\\/\\/host\\/face）も解釈する。
    """
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_SETTINGS_BYTES + 1)
        if len(raw) > MAX_SETTINGS_BYTES:
            return None
        data = json.loads(raw.decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    host = parse_host(data.get("LastOpenedFaceCamera"))
    if host is None:
        return None
    if resolve_lan_ip(host) is None:
        return None  # LAN外解決のホストは検出結果として返さない
    return host


def detect_host(settings_path: Path | None = None) -> str | None:
    """Baballonia 設定から LAN内接続先ホストを検出。失敗/未検出は None。"""
    path = settings_path or default_settings_path()
    return host_from_settings(path)
