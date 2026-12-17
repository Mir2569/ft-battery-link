"""LAN 内機器の / だけを読む取得処理。

- 指定 host/port へ GET / のみ。3xx は失敗扱いとし追跡しない
  （リダイレクトや LAN 外への機器照会を避ける）
- 先頭 prefix_bytes（既定256）バイトだけ読む
- 解決されるIPが私用範囲（LAN内/ループバック）でないホストは拒否
- 映像・設定全文・認証情報は取得しない（先頭バイトのみ）
"""
from __future__ import annotations

import http.client
import ipaddress
import socket

from .soc import PREFIX_BYTES

USER_AGENT = "ft-battery-bridge/0.1.0 (personal battery display tool)"


class FetchError(Exception):
    """取得失敗（接続・ステータス・LAN外拒否など）。"""


def resolve_is_lan(host: str) -> bool:
    """ホストが LAN 内（私用IP/ループバック）に解決されるか。"""
    try:
        ip = socket.gethostbyname(host)
    except socket.gaierror:
        return False
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return addr.is_private or addr.is_loopback


def fetch_prefix(
    host: str,
    port: int,
    timeout: float = 5.0,
    prefix_bytes: int = PREFIX_BYTES,
) -> bytes:
    """GET / の先頭 prefix_bytes を返す。失敗は FetchError。"""
    if not resolve_is_lan(host):
        raise FetchError(f"LAN内解決できないホストは照会しません: {host}")
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", "/", headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
        resp = conn.getresponse()
        if resp.status != 200:
            # 3xx（リダイレクト）も失敗扱い。別の機器照会にしない。
            raise FetchError(f"HTTPステータス {resp.status}（200のみ許容）")
        return resp.read(prefix_bytes)
    except (OSError, http.client.HTTPException) as exc:
        raise FetchError(str(exc)) from exc
    finally:
        conn.close()
