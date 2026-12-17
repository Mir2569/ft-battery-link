"""設定名（MDNS名）の名前解決。

Windows の標準解決器（socket.getaddrinfo）を使い、単発の解決のみ行う。
mDNS スキャン・自動書き込みは行わない。

解決失敗は「名前解決失敗」として扱い、機器の消失や未対応を断定しない。
（.local 名は標準DNSでは解決できないことがあるため失敗=不明扱い）
"""
from __future__ import annotations

import socket


def mdns_full_name(name: str) -> str:
    """mDNS 完全名を返す。

    実測（2026-12-17）で機器の window.__MDNS は "nareface" のような短名
    （.local 無し）。mDNS の標準形として .local を一度だけ補う。
    既に .local で終わる名前は二重付加しない（"nareface.local.local" を作らない）。
    """
    if not isinstance(name, str):
        return ""
    n = name.strip().lower()
    if not n:
        return ""
    if n.endswith(".local"):
        return n
    return f"{n}.local"


def resolve_name(name: str) -> str | None:
    """設定名を IPv4 アドレスに解決。失敗は None（消失の断定しない）。

    短名は mdns_full_name で .local を補ってから単発解決する。
    """
    full = mdns_full_name(name)
    if not full:
        return None
    try:
        infos = socket.getaddrinfo(full, None, socket.AF_INET, socket.SOCK_STREAM)
    except (socket.gaierror, OSError, UnicodeError):
        return None
    if not infos:
        return None
    return infos[0][4][0]
