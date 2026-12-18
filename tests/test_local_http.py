import http.client
import json
import queue
import socket
import sys
import threading
from unittest.mock import MagicMock, Mock

import pytest

from ft_battery_link import __main__ as entry, auto_start, config, gui
from ft_battery_link.engine import BatteryMonitor, BatterySnapshot, STATE_EXPIRED, STATE_FAILED, STATE_OK
from ft_battery_link.icons import PNG_SIGNATURE, asset_path
from ft_battery_link.local_http import (
    HTTP_ACTIVE,
    HTTP_CONFLICT,
    HTTP_DISABLED,
    HTTP_WAITING,
    LOCAL_HTTP_ICON_PATH,
    LOCAL_HTTP_PATH,
    LocalBatteryServer,
    allowed_origin,
)
from ft_battery_link.notify import ThresholdNotifier


def _request(
    port: int,
    method: str = "GET",
    path: str = LOCAL_HTTP_PATH,
    host: str | None = None,
    origin: str | None = None,
    extra_headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(2.0)
    sock.connect(("127.0.0.1", port))
    conn.sock = sock
    try:
        conn.putrequest(method, path, skip_host=True)
        if host is not None:
            conn.putheader("Host", host)
        if origin is not None:
            conn.putheader("Origin", origin)
        if extra_headers:
            for k, v in extra_headers.items():
                conn.putheader(k, v)
        conn.putheader("Connection", "close")
        conn.endheaders()
        resp = conn.getresponse()
        body = resp.read()
        headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, headers, body
    finally:
        conn.close()


def test_soc_boundaries_and_minimal_payload():
    value: list[object] = [0]
    srv = LocalBatteryServer(lambda: value[0], port=0)  # type: ignore[arg-type]
    assert srv.start() is True
    try:
        port = srv.bound_port
        assert port is not None
        host = f"127.0.0.1:{port}"
        for valid in (0, 50, 100):
            value[0] = valid
            status, headers, body = _request(port, "GET", "/ft", host=host)
            assert status == 200
            assert headers["content-type"] == "application/json"
            assert headers["cache-control"] == "no-store"
            assert json.loads(body) == valid
            assert "access-control-allow-origin" not in headers
        for invalid in (-1, 101, True, False, "99", None):
            value[0] = invalid
            status, _, body = _request(port, "GET", "/ft", host=host)
            assert status == 200
            assert body == b"null"
    finally:
        srv.stop()


def test_expiry_target_switch_and_no_extra_fetch_or_notify():
    now = [100.0]
    fetches: list[str] = []

    def fetch_fn(h, p):
        fetches.append(h)
        return b'window.__SOC=18; window.__VER="1.0.4c"; window.__MDNS="cam";', "10.0.0.7"

    notifier = ThresholdNotifier((20, 10, 5), 25)
    monitor = BatteryMonitor(
        host="10.0.0.7",
        fetch_fn=fetch_fn,
        clock=lambda: now[0],
        expire_seconds=75,
        notifier=notifier,
        mdns_resolve=lambda _: None,
    )
    app = gui.App.__new__(gui.App)
    app.settings = config.Settings(expire_seconds=75)
    app.monitor = monitor
    app._snap_lock = threading.Lock()
    app._target_pending = False
    app._snapshot = monitor.tick(now[0])
    assert app._snapshot.notification_level == 20

    srv = LocalBatteryServer(app._shared_soc, port=0, clock=lambda: now[0])
    assert srv.start() is True
    try:
        port = srv.bound_port
        assert port is not None
        host = f"127.0.0.1:{port}"
        for _ in range(5):
            status, _, body = _request(port, "GET", "/ft", host=host)
            assert status == 200 and body == b"18"
        assert len(fetches) == 1
        assert monitor.tick(now[0] + 30).notification_level is None

        with app._snap_lock:
            app._target_pending = True
        assert _request(port, "GET", "/ft", host=host)[2] == b"null"
        with app._snap_lock:
            app._target_pending = False
        assert _request(port, "GET", "/ft", host=host)[2] == b"18"

        now[0] = 176.0
        assert _request(port, "GET", "/ft", host=host)[2] == b"null"

        with app._snap_lock:
            app._snapshot = BatterySnapshot(None, None, None, STATE_EXPIRED)
        assert _request(port, "GET", "/ft", host=host)[2] == b"null"
    finally:
        srv.stop()


def test_rejects_bad_host_path_method_without_recording_read():
    now = [10.0]
    srv = LocalBatteryServer(lambda: 77, port=0, clock=lambda: now[0])
    assert srv.start() is True
    try:
        port = srv.bound_port
        assert port is not None
        valid_host = f"127.0.0.1:{port}"

        for bad_host in (f"localhost:{port}", f"evil.example:{port}", "127.0.0.1", None):
            st, hdrs, body = _request(port, "GET", "/ft", host=bad_host, origin="http://127.0.0.1:3000")
            assert st == 403 and body == b""
            assert "access-control-allow-origin" not in hdrs

        for bad_path in ("/", "/ota", "/ft?x=1", "/ft/"):
            st, hdrs, body = _request(port, "GET", bad_path, host=valid_host, origin="http://127.0.0.1:3000")
            assert st == 404 and body == b""
            assert "access-control-allow-origin" not in hdrs

        for bad_method in ("POST", "PUT", "DELETE", "HEAD"):
            st, hdrs, body = _request(port, bad_method, "/ft", host=valid_host, origin="http://127.0.0.1:3000")
            assert st == 405 and body == b""
            assert hdrs.get("allow") == "GET, OPTIONS"
            assert "access-control-allow-origin" not in hdrs

        assert srv.status(now[0]) == HTTP_WAITING
    finally:
        srv.stop()


def test_origin_policy_and_options_preflight():
    now = [10.0]
    srv = LocalBatteryServer(lambda: 64, port=0, clock=lambda: now[0])
    assert srv.start() is True
    try:
        port = srv.bound_port
        assert port is not None
        host = f"127.0.0.1:{port}"

        for bad_origin in (
            "https://example.com",
            "https://127.0.0.1:3000",
            "http://example.com",
            "http://192.168.0.7",
            "http://user:pass@127.0.0.1:3000",
            "http://127.0.0.1/app",
            "http://127.0.0.1?q=1",
        ):
            assert allowed_origin(bad_origin) is None
            st, hdrs, body = _request(port, "GET", "/ft", host=host, origin=bad_origin)
            assert st == 403 and body == b""
            assert "access-control-allow-origin" not in hdrs
        assert srv.status(now[0]) == HTTP_WAITING

        for good_origin in (
            "null",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
            "http://[::1]:8080",
            "file://",
            "coui://local",
        ):
            assert allowed_origin(good_origin) == good_origin
            st_opt, hdrs_opt, body_opt = _request(
                port,
                "OPTIONS",
                "/ft",
                host=host,
                origin=good_origin,
                extra_headers={"Access-Control-Request-Private-Network": "true"},
            )
            assert st_opt == 204 and body_opt == b""
            assert hdrs_opt.get("access-control-allow-origin") == good_origin
            if good_origin == "null":
                assert "access-control-allow-private-network" not in hdrs_opt
            else:
                assert hdrs_opt.get("access-control-allow-private-network") == "true"
        assert srv.status(now[0]) == HTTP_WAITING

        st_get, hdrs_get, body_get = _request(port, "GET", "/ft", host=host, origin="null")
        assert st_get == 200 and body_get == b"64"
        assert hdrs_get.get("access-control-allow-origin") == "null"
        assert "access-control-allow-private-network" not in hdrs_get
        assert srv.status(now[0]) == HTTP_ACTIVE
    finally:
        srv.stop()


def test_lifecycle_port_release_and_conflict():
    now = [100.0]
    srv = LocalBatteryServer(lambda: 55, port=0, recent_seconds=60.0, clock=lambda: now[0])
    assert srv.status(now[0]) == HTTP_DISABLED
    assert srv.start() is True
    port = srv.bound_port
    assert port is not None
    assert srv.status(now[0]) == HTTP_WAITING

    st, _, body = _request(port, "GET", "/ft", host=f"127.0.0.1:{port}")
    assert st == 200 and body == b"55"
    assert srv.status(now[0]) == HTTP_ACTIVE
    assert srv.status(now[0] + 61.0) == HTTP_WAITING

    srv.stop()
    assert srv.status(now[0]) == HTTP_DISABLED
    assert srv.running is False

    # 停止後は接続拒否になる（待受終了）
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        assert probe.connect_ex(("127.0.0.1", port)) != 0
    finally:
        probe.close()

    # 未使用セッションの stop() 直後は TIME_WAIT なしで同ポートへ再バインド可能（OSへの即解放）
    idle_srv = LocalBatteryServer(lambda: 55, port=0, clock=lambda: now[0])
    assert idle_srv.start() is True
    idle_port = idle_srv.bound_port
    assert idle_port is not None
    idle_srv.stop()
    rebind = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        rebind.bind(("127.0.0.1", idle_port))
    finally:
        rebind.close()

    # 別ソケットが占有中のポートでは HTTP_CONFLICT となり、通常の監視と通知は継続する
    occupier = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        occupier.bind(("127.0.0.1", 0))
        occupier.listen(1)
        conflict_port = occupier.getsockname()[1]
        conflict_srv = LocalBatteryServer(lambda: 55, port=conflict_port, clock=lambda: now[0])
        assert conflict_srv.start() is False
        assert conflict_srv.status(now[0]) == HTTP_CONFLICT

        notifier = ThresholdNotifier()
        monitor = BatteryMonitor(
            host="10.0.0.7",
            fetch_fn=lambda *_: (b"window.__SOC=15;", "10.0.0.7"),
            notifier=notifier,
        )
        snap = monitor.tick(0)
        assert snap.state == "ok" and snap.soc == 15 and snap.notification_level == 20
    finally:
        occupier.close()


def test_gui_local_http_toggle_and_preview(monkeypatch):
    app = MagicMock(settings=config.Settings(), _commands=queue.Queue())
    app.ws.connected = False
    app.threshold_var.get.return_value = "20,10,5"
    app.host_var.get.return_value = ""
    app.auto_start_var.get.return_value = False
    app.fw_auto_var.get.return_value = False
    app.local_http_var.get.return_value = True
    srv = LocalBatteryServer(port=0)
    app.local_http = srv
    monkeypatch.setattr(auto_start, "disable", lambda: True)

    try:
        gui.App.save(app)
        assert app.settings.local_http_enabled is True
        assert srv.running is True
        assert config.load_settings().local_http_enabled is True

        app.local_http_var.get.return_value = False
        gui.App.save(app)
        assert app.settings.local_http_enabled is False
        assert srv.running is False
    finally:
        srv.stop()

    monkeypatch.setattr(sys, "argv", ["app", "--preview"])
    for key in ("load_settings", "load_verified_ip", "default_settings_path"):
        monkeypatch.setattr(entry, key, Mock(side_effect=AssertionError))
    mock_app, mock_ws, mock_http = Mock(), Mock(), Mock()
    monkeypatch.setattr(entry, "App", mock_app)
    monkeypatch.setattr(entry, "XSOverlayClient", mock_ws)
    monkeypatch.setattr(entry, "LocalBatteryServer", mock_http)
    assert entry._run() == 0
    mock_app.return_value.local_http_cb.config.assert_called_with(state="disabled")
    mock_http.return_value.start.assert_not_called()
    mock_http.return_value.stop.assert_called_once()


def test_icon_endpoint_serves_png_without_affecting_status_or_fetch():
    now = [100.0]
    fetches: list[str] = []

    def fetch_fn(h, p):
        fetches.append(h)
        return b'window.__SOC=42; window.__MDNS="cam";', "10.0.0.7"

    monitor = BatteryMonitor(
        host="10.0.0.7",
        fetch_fn=fetch_fn,
        clock=lambda: now[0],
        mdns_resolve=lambda _: None,
    )
    snap = monitor.tick(now[0])
    assert snap.soc == 42 and len(fetches) == 1

    srv = LocalBatteryServer(lambda: snap.soc, port=0, clock=lambda: now[0])
    assert srv.start() is True
    try:
        port = srv.bound_port
        assert port is not None
        host = f"127.0.0.1:{port}"
        expected_png = asset_path("app_icon.png").read_bytes()

        status, headers, body = _request(port, "GET", LOCAL_HTTP_ICON_PATH, host=host)
        assert status == 200
        assert headers["content-type"] == "image/png"
        assert headers["cache-control"] == "no-store"
        assert headers["x-content-type-options"] == "nosniff"
        assert body.startswith(PNG_SIGNATURE)
        assert body == expected_png
        assert "access-control-allow-origin" not in headers
        # /icon.png の取得では fetch や HTTP_ACTIVE 遷移を起こさない
        assert len(fetches) == 1
        assert srv.status(now[0]) == HTTP_WAITING

        st_ft, _, body_ft = _request(port, "GET", LOCAL_HTTP_PATH, host=host)
        assert st_ft == 200 and body_ft == b"42"
        assert srv.status(now[0]) == HTTP_ACTIVE
    finally:
        srv.stop()

    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        assert probe.connect_ex(("127.0.0.1", port)) != 0
    finally:
        probe.close()


def test_icon_endpoint_security_cors_and_missing_fallback():
    now = [10.0]
    srv = LocalBatteryServer(lambda: 80, port=0, clock=lambda: now[0])
    assert srv.start() is True
    try:
        port = srv.bound_port
        assert port is not None
        host = f"127.0.0.1:{port}"

        for bad_host in (f"localhost:{port}", f"evil.example:{port}", "127.0.0.1", None):
            st, hdrs, body = _request(
                port, "GET", LOCAL_HTTP_ICON_PATH, host=bad_host, origin="http://127.0.0.1:3000"
            )
            assert st == 403 and body == b""
            assert "access-control-allow-origin" not in hdrs

        for bad_path in ("/icon", "/icon.png?x=1", "/icon.png/"):
            st, hdrs, body = _request(
                port, "GET", bad_path, host=host, origin="http://127.0.0.1:3000"
            )
            assert st == 404 and body == b""
            assert "access-control-allow-origin" not in hdrs

        for bad_method in ("POST", "PUT", "DELETE", "HEAD"):
            st, hdrs, body = _request(
                port, bad_method, LOCAL_HTTP_ICON_PATH, host=host, origin="http://127.0.0.1:3000"
            )
            assert st == 405 and body == b""
            assert hdrs.get("allow") == "GET, OPTIONS"
            assert "access-control-allow-origin" not in hdrs

        for bad_origin in ("https://example.com", "http://example.com", "http://192.168.0.7"):
            st, hdrs, body = _request(port, "GET", LOCAL_HTTP_ICON_PATH, host=host, origin=bad_origin)
            assert st == 403 and body == b""
            assert "access-control-allow-origin" not in hdrs

        for good_origin in ("null", "http://127.0.0.1:3000", "coui://local"):
            st_opt, hdrs_opt, body_opt = _request(
                port,
                "OPTIONS",
                LOCAL_HTTP_ICON_PATH,
                host=host,
                origin=good_origin,
                extra_headers={"Access-Control-Request-Private-Network": "true"},
            )
            assert st_opt == 204 and body_opt == b""
            assert hdrs_opt.get("access-control-allow-origin") == good_origin
            if good_origin == "null":
                assert "access-control-allow-private-network" not in hdrs_opt
            else:
                assert hdrs_opt.get("access-control-allow-private-network") == "true"

            st_get, hdrs_get, body_get = _request(
                port, "GET", LOCAL_HTTP_ICON_PATH, host=host, origin=good_origin
            )
            assert st_get == 200 and body_get.startswith(PNG_SIGNATURE)
            assert hdrs_get.get("content-type") == "image/png"
            assert hdrs_get.get("access-control-allow-origin") == good_origin
            if good_origin == "null":
                assert "access-control-allow-private-network" not in hdrs_get
            else:
                assert hdrs_get.get("access-control-allow-private-network") == "true"
        assert srv.status(now[0]) == HTTP_WAITING
    finally:
        srv.stop()

    for bad_provider in (
        lambda: None,
        lambda: b"not-a-png",
        MagicMock(side_effect=OSError("disk error")),
    ):
        broken_srv = LocalBatteryServer(lambda: 80, port=0, icon_provider=bad_provider)
        assert broken_srv.start() is True
        try:
            bport = broken_srv.bound_port
            assert bport is not None
            bhost = f"127.0.0.1:{bport}"
            st_icon, _, body_icon = _request(bport, "GET", LOCAL_HTTP_ICON_PATH, host=bhost)
            assert st_icon == 404 and body_icon == b""
            st_ft, _, body_ft = _request(bport, "GET", LOCAL_HTTP_PATH, host=bhost)
            assert st_ft == 200 and body_ft == b"80"
        finally:
            broken_srv.stop()


def test_http_hardening_keepalive_trace_headers_provider_and_lifecycle():
    with pytest.raises(ValueError):
        LocalBatteryServer(host="0.0.0.0", port=0)

    def failing_provider():
        raise RuntimeError("boom")

    srv = LocalBatteryServer(failing_provider, port=0)
    assert srv.start() is True
    try:
        port = srv.bound_port
        assert port is not None
        host = f"127.0.0.1:{port}"

        # provider 例外時は 200 null を返しハンドラが落ちない
        st, hdrs, body = _request(port, "GET", "/ft", host=host)
        assert st == 200 and body == b"null"
        assert hdrs.get("server") == "ft-battery-link"
        assert hdrs.get("connection") == "close"

        # ボディ付き POST /ft で 405 + Connection: close を返し後続スモークリクエストを実行させない
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2.0)
        sock.connect(("127.0.0.1", port))
        try:
            smuggled = f"GET /ft HTTP/1.1\r\nHost: {host}\r\n\r\n".encode("ascii")
            req = (
                f"POST /ft HTTP/1.1\r\nHost: {host}\r\n"
                f"Content-Length: {len(smuggled)}\r\n\r\n"
            ).encode("ascii") + smuggled
            sock.sendall(req)
            raw = b""
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                raw += chunk
        finally:
            sock.close()
        assert raw.startswith(b"HTTP/1.1 405")
        assert b"200 OK" not in raw

        # TRACE は Host/Origin 検証を通り、正当ヘッダでも HTML 501 ではなく空 405 になる
        st_bad, _, body_bad = _request(port, "TRACE", "/ft", host=f"evil:{port}")
        assert st_bad == 403 and body_bad == b""
        st_trace, hdrs_trace, body_trace = _request(port, "TRACE", "/ft", host=host)
        assert st_trace == 405 and body_trace == b""
        assert hdrs_trace.get("server") == "ft-battery-link"

        # 重複 Host / 重複 Origin を拒否
        sock2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock2.settimeout(2.0)
        sock2.connect(("127.0.0.1", port))
        try:
            sock2.sendall(
                f"GET /ft HTTP/1.1\r\nHost: {host}\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode("ascii")
            )
            assert sock2.recv(1024).startswith(b"HTTP/1.1 403")
        finally:
            sock2.close()

        sock3 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock3.settimeout(2.0)
        sock3.connect(("127.0.0.1", port))
        try:
            sock3.sendall(
                f"GET /ft HTTP/1.1\r\nHost: {host}\r\nOrigin: http://127.0.0.1:3000\r\nOrigin: http://127.0.0.1:3000\r\nConnection: close\r\n\r\n".encode("ascii")
            )
            assert sock3.recv(1024).startswith(b"HTTP/1.1 403")
        finally:
            sock3.close()
    finally:
        srv.stop()

    # 並行 start / stop でも状態不整合や例外を起こさない
    race_srv = LocalBatteryServer(lambda: 50, port=0)
    errors: list[Exception] = []

    def worker(op: str) -> None:
        try:
            if op == "start":
                race_srv.start()
            else:
                race_srv.stop()
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=("start" if i % 2 == 0 else "stop",)) for i in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5.0)
    race_srv.stop()
    assert errors == []
    assert race_srv.running is False
