"""互換用のローカル限定 HTTP バッテリー残量サーバー。

- 有効時のみ 127.0.0.1:42137（既定）で待ち受け、GET /ft に 0〜100 の整数
  または null（未取得・失効・切替中）を JSON で返す
- あわせて GET /icon.png で同梱アプリアイコン（PNG）を返す（GET /icon.png は
  機器通信や通知を増やさず、GET /ft の読み取り状態や HTTP_ACTIVE 判定に影響しない）
- 既にアプリが取得済みの残量だけを共有し、表示側のポーリングで機器通信や
  通知を増やさない。IP・設定・FW版・認証情報は応答に含めない
- Host（127.0.0.1:<port>）・パス（/ft または /icon.png 完全一致）・メソッド（GET/OPTIONS）を
  厳格検証し、外部サイト（https:// や非ローカル http://）の Origin を拒否する
- 無効化・終了時にポートを解放し、ポート競合時は監視・通知を継続したまま
  HTTP_CONFLICT として区別する
"""
from __future__ import annotations

import ipaddress
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import urlsplit

from .icons import PNG_SIGNATURE, load_app_icon_png
from .soc import validate_soc

LOCAL_HTTP_HOST = "127.0.0.1"
LOCAL_HTTP_PORT = 42137
LOCAL_HTTP_PATH = "/ft"
LOCAL_HTTP_ICON_PATH = "/icon.png"
RECENT_READ_SECONDS = 60.0
MAX_CONCURRENT_REQUESTS = 16

_ALLOWED_PATHS = frozenset({LOCAL_HTTP_PATH, LOCAL_HTTP_ICON_PATH})

HTTP_DISABLED = "disabled"
HTTP_WAITING = "waiting"
HTTP_ACTIVE = "active"
HTTP_CONFLICT = "conflict"

_ALLOWED_LOCAL_SCHEMES = frozenset({"file", "coui", "app", "xsoverlay"})
_ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _check_origin(origin: str | None) -> tuple[bool, str | None]:
    """Origin ヘッダを検証し、(許可可否, 応答に付与する CORS Origin) を返す。"""
    if origin is None:
        return True, None
    if origin != origin.strip() or any(ord(c) < 32 or ord(c) == 127 for c in origin):
        return False, None
    if origin == "null":
        return True, "null"
    try:
        parts = urlsplit(origin)
        port = parts.port
    except ValueError:
        return False, None
    scheme = parts.scheme.lower()
    if scheme == "https":
        return False, None
    if scheme == "http":
        if parts.username is not None or parts.password is not None:
            return False, None
        if parts.hostname not in _ALLOWED_LOOPBACK_HOSTS:
            return False, None
        if parts.path not in ("", "/") or parts.query or parts.fragment:
            return False, None
        if port is not None and not (1 <= port <= 65535):
            return False, None
        return True, origin
    if scheme in _ALLOWED_LOCAL_SCHEMES:
        if parts.query or parts.fragment:
            return False, None
        return True, origin
    return False, None


def allowed_origin(origin: str | None) -> str | None:
    """ブラウザ由来の許可対象 Origin を返す。直接アクセス(None)や拒否対象は None。"""
    ok, cors = _check_origin(origin)
    return cors if ok else None


class _LoopbackHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 8
    # Windows で SO_REUSEADDR を有効にするとポート占有中でも二重バインドできてしまい
    # ポート競合を検知できないため、Windows では無効にする。
    allow_reuse_address = os.name != "nt"

    def __init__(self, host: str, port: int, owner: "LocalBatteryServer") -> None:
        self.owner = owner
        self.bind_host = host
        self._conn_sem = threading.Semaphore(MAX_CONCURRENT_REQUESTS)
        super().__init__((host, port), _LocalBatteryHandler)
        self.bound_port = int(self.server_address[1])

    def process_request(self, request, client_address) -> None:
        if not self._conn_sem.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._conn_sem.release()
            raise

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._conn_sem.release()


class _LocalBatteryHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def setup(self) -> None:
        super().setup()
        self.request.settimeout(2.0)

    def version_string(self) -> str:
        return "ft-battery-link"

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _send_empty(self, status: int, extra_headers: dict[str, str] | None = None) -> None:
        self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        if code == 501 and getattr(self, "headers", None) is not None:
            self._method_not_allowed()
            return
        if not hasattr(self, "request_version"):
            self.request_version = "HTTP/1.1"
        self._send_empty(code)

    def _cors_headers(self, cors_origin: str | None) -> dict[str, str]:
        if cors_origin is None:
            return {}
        headers = {
            "Access-Control-Allow-Origin": cors_origin,
            "Vary": "Origin",
            "Access-Control-Allow-Methods": "GET, OPTIONS",
        }
        # Origin: null（外部サイトの sandbox iframe 等）には PNA 許可を付与しない
        if cors_origin != "null":
            headers["Access-Control-Allow-Private-Network"] = "true"
        return headers

    def _validate_request(self) -> tuple[bool, str | None]:
        expected_host = f"{self.server.bind_host}:{self.server.bound_port}"  # type: ignore[attr-defined]
        hosts = self.headers.get_all("Host") or []
        if len(hosts) != 1 or hosts[0] != expected_host:
            self._send_empty(403)
            return False, None
        if self.path not in _ALLOWED_PATHS:
            self._send_empty(404)
            return False, None
        origins = self.headers.get_all("Origin") or []
        if len(origins) > 1:
            self._send_empty(403)
            return False, None
        ok, cors_origin = _check_origin(origins[0] if origins else None)
        if not ok:
            self._send_empty(403)
            return False, None
        return True, cors_origin

    def do_OPTIONS(self) -> None:
        ok, cors_origin = self._validate_request()
        if not ok:
            return
        self._send_empty(204, self._cors_headers(cors_origin))

    def do_GET(self) -> None:
        ok, cors_origin = self._validate_request()
        if not ok:
            return
        if self.path == LOCAL_HTTP_ICON_PATH:
            icon_bytes = self.server.owner._read_icon()  # type: ignore[attr-defined]
            if icon_bytes is None:
                self._send_empty(404)
                return
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(icon_bytes)))
            self.send_header("Connection", "close")
            for key, value in self._cors_headers(cors_origin).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(icon_bytes)
            return
        soc = self.server.owner._read_soc()  # type: ignore[attr-defined]
        body = json.dumps(soc).encode("ascii")
        # クライアントが応答を受け取る前に記録を確定し、直後の status() 参照との競合を防ぐ
        self.server.owner._record_read()  # type: ignore[attr-defined]
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        for key, value in self._cors_headers(cors_origin).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _method_not_allowed(self) -> None:
        ok, _ = self._validate_request()
        if not ok:
            return
        self._send_empty(405, {"Allow": "GET, OPTIONS"})

    do_POST = _method_not_allowed
    do_PUT = _method_not_allowed
    do_DELETE = _method_not_allowed
    do_PATCH = _method_not_allowed
    do_HEAD = _method_not_allowed


class LocalBatteryServer:
    """127.0.0.1 専用の残量共有 HTTP サーバー管理クラス。"""

    def __init__(
        self,
        provider: Callable[[], int | None] | None = None,
        *,
        host: str = LOCAL_HTTP_HOST,
        port: int = LOCAL_HTTP_PORT,
        recent_seconds: float = RECENT_READ_SECONDS,
        clock: Callable[[], float] | None = None,
        icon_provider: Callable[[], bytes | None] | None = None,
    ) -> None:
        try:
            addr = ipaddress.ip_address(host)
        except ValueError as exc:
            raise ValueError("ループバックアドレスのみバインドできます") from exc
        if not addr.is_loopback:
            raise ValueError("ループバックアドレスのみバインドできます")
        self._provider = provider or (lambda: None)
        self._icon_provider = icon_provider or load_app_icon_png
        self._host = host
        self._port = port
        self._recent_seconds = recent_seconds
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._lifecycle_lock = threading.Lock()
        self._server: _LoopbackHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._stop_thread: threading.Thread | None = None
        self._running = False
        self._conflict = False
        self._bound_port: int | None = None
        self._last_read: float | None = None

    @property
    def running(self) -> bool:
        with self._lock:
            return self._running

    @property
    def bound_port(self) -> int | None:
        with self._lock:
            return self._bound_port

    def set_provider(self, provider: Callable[[], int | None]) -> None:
        with self._lock:
            self._provider = provider

    def _read_soc(self) -> int | None:
        with self._lock:
            provider = self._provider
        try:
            return validate_soc(provider())
        except Exception:
            return None

    def _read_icon(self) -> bytes | None:
        with self._lock:
            icon_provider = self._icon_provider
        try:
            data = icon_provider()
        except Exception:
            return None
        if not isinstance(data, bytes) or not data.startswith(PNG_SIGNATURE):
            return None
        return data

    def _record_read(self) -> None:
        now = self._clock()
        with self._lock:
            self._last_read = now

    def start(self) -> bool:
        """サーバーを起動する。既に起動中なら True、ポート競合時は False。"""
        with self._lock:
            pending_stop = self._stop_thread
        if pending_stop is not None and pending_stop.is_alive():
            pending_stop.join(timeout=2.5)
        with self._lifecycle_lock:
            with self._lock:
                if self._running and self._server is not None:
                    return True
                self._conflict = False
            try:
                server = _LoopbackHTTPServer(self._host, self._port, self)
            except OSError:
                with self._lock:
                    self._conflict = True
                    self._running = False
                    self._bound_port = None
                return False

            thread = threading.Thread(
                target=server.serve_forever,
                kwargs={"poll_interval": 0.2},
                daemon=True,
            )
            with self._lock:
                self._server = server
                self._thread = thread
                self._running = True
                self._conflict = False
                self._bound_port = server.bound_port
                self._last_read = None
            thread.start()
            return True

    def stop(self) -> None:
        """サーバーを停止してポートを解放する。"""
        with self._lifecycle_lock:
            with self._lock:
                server = self._server
                thread = self._thread
                self._server = None
                self._thread = None
                self._running = False
                self._conflict = False
                self._bound_port = None
                self._last_read = None
            if server is not None:
                try:
                    server.shutdown()
                except OSError:
                    pass
                try:
                    server.server_close()
                except OSError:
                    pass
            if thread is not None:
                thread.join(timeout=2.0)

    def stop_async(self) -> None:
        """GUI スレッドをブロックせずにサーバーを停止する。"""
        with self._lock:
            self._running = False
            self._conflict = False
            self._bound_port = None
            self._last_read = None
        t = threading.Thread(target=self.stop, daemon=True)
        with self._lock:
            self._stop_thread = t
        t.start()

    def status(self, now: float | None = None) -> str:
        """disabled / waiting / active / conflict のいずれかを返す。"""
        now = self._clock() if now is None else now
        with self._lock:
            if self._conflict:
                return HTTP_CONFLICT
            if not self._running:
                return HTTP_DISABLED
            if self._last_read is not None and now - self._last_read <= self._recent_seconds:
                return HTTP_ACTIVE
            return HTTP_WAITING
