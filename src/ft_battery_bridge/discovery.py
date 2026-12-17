"""接続先自動検出（Baballonia の LocalSettings.json）。

架空の HTTP /face JSON 要求は廃止した（一次資料で存在を確認できない）。
主経路はユーザーPC上の Baballonia 設定ファイル LocalSettings.json の
LastOpenedFaceCamera（値は "http://<host>/face" 形式のカメラURL）から
ホストのみ抽出する。設定全文・映像・認証情報は取得保存しない
（対象キーの値だけを regex で取り出し、生値をログに出さない）。

検出失敗・ファイル不在・形式不明は None を返す。消失と断定しない。
LAN外に解決されるホストは拒否する。
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from .fetch import resolve_lan_ip

# Baballonia の設定ファイル既定位置（アプリ既定の保存場所。個人のパスではない）
def default_settings_path() -> Path:
    base = os.environ.get("APPDATA")
    if not base:
        base = os.path.expanduser("~")
    return Path(base) / "ProjectBabble" / "ApplicationData" / "LocalSettings.json"


_KEY_RE = re.compile(r'"LastOpenedFaceCamera"\s*:\s*"([^"]*)"')

# Windows のデバイスパス・ローカルパスは接続先として拒否
_DEVICE_PATH_PREFIXES = ("C:\\", "\\\\?", "\\")


class DiscoveryError(Exception):
    """検出失敗（応答形式不明・LAN外など）。"""


def parse_host(value: str) -> str | None:
    """「192.168.0.7」「192.168.0.7:80」「http://host/face」からホスト部分を取り出す。

    厳格化: URLのユーザー情報（user:pass@）は拒否、ポートは1〜65535のみ、
    Windowsデバイスパス・ローカルパスは拒否、スキームは http のみ受理。
    """
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value:
        return None
    if value.startswith(_DEVICE_PATH_PREFIXES):
        return None
    if "://" in value:
        try:
            parts = urlsplit(value)
        except ValueError:
            return None
        if parts.scheme != "http":
            return None
        if parts.username or parts.password:
            return None  # 認証情報入りURLは拒否
        try:
            port = parts.port
        except ValueError:
            return None  # 範囲外ポート（65536等）は urlsplit が例外を出す
        if port is not None and not (1 <= port <= 65535):
            return None
        host = parts.hostname
        if not host or host.startswith(_DEVICE_PATH_PREFIXES):
            return None
        return host
    head = value.split("/")[0]
    if head.count(":") == 1:
        host, _, port = head.partition(":")
        if not port.isdigit() or not (1 <= int(port) <= 65535):
            return None
        return host or None
    return head or None


def host_from_settings(path: Path) -> str | None:
    """LocalSettings.json から LastOpenedFaceCamera の値だけを取り出しホストを返す。

    失敗（不在・破損・キー欠落・空値・別形式）は None。値の生文字列は返さない。
    """
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    m = _KEY_RE.search(text)
    if m is None:
        return None
    host = parse_host(m.group(1))
    if host is None:
        return None
    if resolve_lan_ip(host) is None:
        return None  # LAN外解決のホストは検出結果として返さない
    return host


def detect_host(settings_path: Path | None = None) -> str | None:
    """Baballonia 設定から LAN内接続先ホストを検出。失敗/未検出は None。"""
    path = settings_path or default_settings_path()
    return host_from_settings(path)
