"""接続先自動検出（Baballonia の /face）と手動ホスト。

Baballonia の /face 応答形式・LocalSettings の形式は一次資料で未確認（保留）。
したがって最小限のキー（host / ip / address / LastOpenedFaceCamera）だけを
汎用的に探索し、接続先ホストのみ抽出する。設定全文・映像・認証情報を
取得/保存しない。LAN外に解決されるホストは拒否する。
"""
from __future__ import annotations

import json
from urllib.parse import urlsplit

from .fetch import resolve_is_lan

CANDIDATE_KEYS = ("host", "ip", "address", "LastOpenedFaceCamera", "lastOpenedFaceCamera")


class DiscoveryError(Exception):
    """検出失敗（応答形式不明・LAN外など）。"""


def parse_host(value: str) -> str | None:
    """「192.168.0.7」「192.168.0.7:80」「http://host/」からホスト部分を取り出す。"""
    value = value.strip()
    if not value:
        return None
    if "://" in value:
        parts = urlsplit(value)
        return parts.hostname
    host = value.split("/")[0]
    if host.count(":") == 1:
        host, _, port = host.partition(":")
        if port.isdigit():
            return host
    return host or None


def host_from_face_payload(payload: object) -> str | None:
    """JSONオブジェクトから接続先ホストらしき値を1つ抽出する。"""
    if isinstance(payload, str):
        return parse_host(payload)
    if isinstance(payload, dict):
        for key in CANDIDATE_KEYS:
            v = payload.get(key)
            if isinstance(v, str):
                host = parse_host(v)
                if host:
                    return host
        # 1階層の入れ子も探索（応答形式未確認のため保守的に）
        for v in payload.values():
            if isinstance(v, dict):
                for key in CANDIDATE_KEYS:
                    inner = v.get(key)
                    if isinstance(inner, str):
                        host = parse_host(inner)
                        if host:
                            return host
    return None


def get_face_json(url: str, timeout: float = 5.0) -> object:
    """/face の JSON だけを読む（200のみ、リダイレクト追跡なし）。"""
    import http.client

    parts = urlsplit(url)
    if parts.scheme != "http":
        raise DiscoveryError("http URLのみ許容（LAN内取得）")
    if not resolve_is_lan(parts.hostname or ""):
        raise DiscoveryError("LAN内解決できない検出先は照会しません")
    conn = http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=timeout)
    try:
        conn.request("GET", parts.path or "/", headers={"User-Agent": "ft-battery-bridge/0.1.0"})
        resp = conn.getresponse()
        if resp.status != 200:
            raise DiscoveryError(f"HTTPステータス {resp.status}")
        # 検出には十分。全文保存しないため先頭4KBまでしか読まない。
        body = resp.read(4096)
        try:
            return json.loads(body.decode("utf-8", errors="replace"))
        except json.JSONDecodeError as exc:
            raise DiscoveryError(f"JSON形式不明: {exc}") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise DiscoveryError(str(exc)) from exc
    finally:
        conn.close()


def detect_host(face_url: str, timeout: float = 5.0) -> str | None:
    """Baballonia /face から LAN内接続先ホストを検出。失敗/未検出は None。"""
    try:
        payload = get_face_json(face_url, timeout=timeout)
    except DiscoveryError:
        return None
    host = host_from_face_payload(payload)
    if host and resolve_is_lan(host):
        return host
    return None
