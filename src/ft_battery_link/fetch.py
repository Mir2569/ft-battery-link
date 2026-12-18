"""LAN 内機器の / だけを読む取得処理。

- 指定 host/port へ GET / のみ。3xx は失敗扱いとし追跡しない
  （リダイレクトや LAN 外への機器照会を避ける）
- 先頭 prefix_bytes（既定256）バイトだけ読む。映像・設定全文・認証情報を
  取得保存しない
- 名前解決は socket.getaddrinfo で全候補を確認し、IPv4 私用ネットワーク
  （10/8・172.16/12・192.168/16）に全て解決される場合のみ許容する。
  公開IP混在は拒否、ループバックは機器接続先として拒否する
- 検証済みのIPリテラルへ直接接続し、接続時の再名前解決（DNS再バインディング）を避ける
- 機器識別は従来のURL、または有効な残量と設定名の組み合わせで行う。
"""
from __future__ import annotations

import http.client
import ipaddress
import math
import re
import socket
import time

from .mdns import mdns_full_name
from .soc import PREFIX_BYTES, extract

USER_AGENT = "ft-battery-link/0.1.0"
MAX_RESPONSE_BYTES = 16384
MAX_STATUS_READS = 1
_CHUNK_HEX_RE = re.compile(rb"[0-9A-Fa-f]+")

# 機器接続先として許す IPv4 私用ネットワーク（明示列挙。is_private は
# 特殊用途アドレスを含むため使用しない）
LAN_NETWORKS = (
    ipaddress.IPv4Network("10.0.0.0/8"),
    ipaddress.IPv4Network("172.16.0.0/12"),
    ipaddress.IPv4Network("192.168.0.0/16"),
)

# 従来の機器識別マーカー
DEVICE_MARKER = b"http://nareface"


def _is_device_page(data: bytes, prefix_bytes: int = PREFIX_BYTES) -> bool:
    if DEVICE_MARKER in data:
        return True
    # 空文字は設定解除を示す。設定名の欠落とは区別し、名前解決は行わない。
    soc, _, name = extract(data, strict=True, prefix_bytes=prefix_bytes)
    return soc is not None and (name == "" or bool(mdns_full_name(name)))


class _DeadlineBoundedReader:
    """ソケット読み取りの総バイト数と全体デッドラインを強制するラッパ。"""

    def __init__(self, fp, sock, deadline: float, max_bytes: int) -> None:
        self._fp = fp
        self._sock = sock
        self._deadline = deadline
        self._max_bytes = max_bytes
        self._bytes_read = 0

    def _prepare(self, limit: int | None) -> int:
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("応答が制限時間を超えました")
        if self._sock is not None:
            self._sock.settimeout(remaining)
        budget = self._max_bytes - self._bytes_read
        if budget <= 0:
            raise FetchError("応答サイズが上限を超えました")
        if limit is None or limit < 0:
            return budget + 1
        return min(limit, budget + 1)

    def _consume(self, data: bytes) -> bytes:
        self._bytes_read += len(data)
        if self._bytes_read > self._max_bytes:
            raise FetchError("応答サイズが上限を超えました")
        return data

    def readline(self, limit: int = -1) -> bytes:
        capped = self._prepare(limit)
        return self._consume(self._fp.readline(capped))

    def read(self, amt: int | None = -1) -> bytes:
        if amt == 0:
            return b""
        read1_fn = getattr(self._fp, "read1", self._fp.read)
        target = None if amt is None or amt < 0 else amt
        chunks: list[bytes] = []
        total = 0
        while target is None or total < target:
            ask = self._prepare(None if target is None else target - total)
            chunk = self._consume(read1_fn(ask))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        return b"".join(chunks)

    def read1(self, amt: int = -1) -> bytes:
        if amt == 0:
            return b""
        capped = self._prepare(amt)
        return self._consume(self._fp.read1(capped))

    def __getattr__(self, name: str):
        return getattr(self._fp, name)


def _make_bounded_response_class(deadline: float, max_bytes: int):
    class _BoundedHTTPResponse(http.client.HTTPResponse):
        def __init__(self, sock, debuglevel=0, method=None, url=None):
            super().__init__(sock, debuglevel=debuglevel, method=method, url=url)
            self.fp = _DeadlineBoundedReader(self.fp, sock, deadline, max_bytes)
            self._status_reads = 0

        def _read_status(self):
            self._status_reads += 1
            if self._status_reads > MAX_STATUS_READS:
                self.close()
                raise http.client.HTTPException("1xx 応答が多すぎます")
            return super()._read_status()

        def _read_next_chunk_size(self):
            line = self.fp.readline(http.client._MAXLINE + 1)
            if not line or len(line) > http.client._MAXLINE:
                self.close()
                raise http.client.HTTPException("不正なチャンクサイズ")
            raw = line.split(b";", 1)[0].strip()
            if not _CHUNK_HEX_RE.fullmatch(raw):
                self.close()
                raise http.client.HTTPException("不正なチャンクサイズ")
            return int(raw, 16)

    return _BoundedHTTPResponse


class FetchError(Exception):
    """取得失敗（接続・ステータス・LAN外拒否・機器識別失敗など）。"""


def resolve_lan_ip(host: str) -> str | None:
    """ホストが IPv4 私用LAN範囲のみに解決されるならそのIPを返す。

    全解決候補を確認し、1つでもLAN外（公開・ループバック・リンクローカル・
    マルチキャスト等）があれば None を返す（安全側に拒否）。
    """
    if not host:
        return None
    try:
        infos = socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)
    except (OSError, ValueError):
        return None
    ips = []
    for info in infos:
        ip_str = info[4][0]
        try:
            addr = ipaddress.IPv4Address(ip_str)
        except ValueError:
            return None
        if not any(addr in net for net in LAN_NETWORKS):
            return None
        ips.append(ip_str)
    if not ips:
        return None
    return ips[0]


def resolve_is_lan(host: str) -> bool:
    """（互換）ホストが LAN 内のみ解決されるか。ループバックは拒否。"""
    return resolve_lan_ip(host) is not None


def fetch_prefix_with_ip(
    host: str,
    port: int = 80,
    timeout: float = 5.0,
    prefix_bytes: int = PREFIX_BYTES,
    require_marker: bool = True,
) -> tuple[bytes, str]:
    """GET / の先頭 prefix_bytes と、実際に接続した LAN内 IPv4 を返す。

    接続先IPを返すことで、ホスト名接続でも「検証済みIP」を正確に記録できる。
    失敗は FetchError。
    require_marker: 先頭部分に機器識別マーカーが無ければ別機器扱いで拒否。
    （取得失敗・未対応を「消失」と断定しないための識別）
    """
    if type(prefix_bytes) is not int or not 1 <= prefix_bytes <= PREFIX_BYTES:
        raise FetchError("読み取りサイズが範囲外")
    # bool は int のサブクラスだがポートとして拒否（True=1 を通さない）
    if not isinstance(port, int) or isinstance(port, bool) or not (1 <= port <= 65535):
        raise FetchError(f"ポートが範囲外: {port}")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise FetchError("タイムアウトが範囲外")
    ip = resolve_lan_ip(host)
    if ip is None:
        raise FetchError(f"LAN内IPv4に解決できないホストは照会しません: {host}")
    deadline = time.monotonic() + float(timeout)
    conn = http.client.HTTPConnection(ip, port, timeout=float(timeout))
    if isinstance(conn, http.client.HTTPConnection):
        conn.response_class = _make_bounded_response_class(deadline, MAX_RESPONSE_BYTES)
    try:
        conn.request(
            "GET",
            "/",
            headers={"User-Agent": USER_AGENT, "Accept": "text/html", "Connection": "close"},
        )
        if isinstance(conn, http.client.HTTPConnection) and getattr(conn, "sock", None) is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("応答が制限時間を超えました")
            conn.sock.settimeout(remaining)
        resp = conn.getresponse()
        if resp.status != 200:
            # 3xx（リダイレクト）も失敗扱い。別の機器照会にしない。
            raise FetchError(f"HTTPステータス {resp.status}（200のみ許容）")
        data = resp.read(prefix_bytes)
        if len(data) > prefix_bytes:
            raise FetchError("読み取りサイズが上限を超えました")
        if require_marker and not _is_device_page(data, prefix_bytes=prefix_bytes):
            raise FetchError("機器識別マーカーなし（FT機器ページとは確認できません。消失は断定しません）")
        return data, ip
    except FetchError:
        raise
    except (OSError, http.client.HTTPException) as exc:
        raise FetchError(str(exc)) from exc
    finally:
        conn.close()


def fetch_prefix(
    host: str,
    port: int = 80,
    timeout: float = 5.0,
    prefix_bytes: int = PREFIX_BYTES,
    require_marker: bool = True,
) -> bytes:
    """GET / の先頭 prefix_bytes を返す（接続IPは返さない互換版）。失敗は FetchError。"""
    data, _ = fetch_prefix_with_ip(host, port, timeout, prefix_bytes, require_marker)
    return data
