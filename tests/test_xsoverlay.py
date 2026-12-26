import asyncio
import base64
import json
import sys
import threading
import time
import types

from ft_battery_link.icons import asset_path
from ft_battery_link.xsoverlay import XSOverlayClient, build_notification_message


def test_envelope_matches_official_docs():
    msg = build_notification_message("FTBatteryLink", "残量20%以下", timeout=5)
    assert msg["sender"] == "FTBatteryLink"
    assert msg["target"] == "xsoverlay"
    assert msg["command"] == "SendNotification"
    # 資料: jsonData は JSON 文字列（ネストオブジェクトではない）
    assert isinstance(msg["jsonData"], str)
    payload = json.loads(msg["jsonData"])
    assert payload["title"] == "残量20%以下"
    assert payload["timeout"] == 5


def test_silent_notification():
    msg = build_notification_message("app", "t")
    payload = json.loads(msg["jsonData"])
    # 資料: audioPath 空 = 無音
    assert payload["audioPath"] == ""
    assert "useBase64Icon" not in payload
    assert "icon" not in payload
    msg2 = build_notification_message("app", "t", silent=False)
    assert json.loads(msg2["jsonData"])["audioPath"] == "default"


def test_notification_icon_base64_and_fallback():
    raw_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\ntest").decode("ascii")
    msg = build_notification_message("app", "t", silent=True, icon_base64=raw_b64)
    payload = json.loads(msg["jsonData"])
    assert payload["audioPath"] == ""
    assert payload["useBase64Icon"] is True
    assert payload["icon"] == raw_b64

    msg_loud = build_notification_message("app", "t", silent=False, icon_base64=raw_b64)
    payload_loud = json.loads(msg_loud["jsonData"])
    assert payload_loud["audioPath"] == "default"
    assert payload_loud["useBase64Icon"] is True
    assert payload_loud["icon"] == raw_b64

    for invalid_icon in (
        None,
        "",
        "   ",
        f"data:image/png;base64,{raw_b64}",
        "not!valid!base64",
    ):
        fallback = build_notification_message("app", "t", icon_base64=invalid_icon)  # type: ignore[arg-type]
        fb_payload = json.loads(fallback["jsonData"])
        assert "useBase64Icon" not in fb_payload
        assert "icon" not in fb_payload


class _FakeConn:
    """websockets.connect の偽物（async with 対応・無限受信）。"""

    def __init__(self, ws):
        self.ws = ws

    async def __aenter__(self):
        return self.ws

    async def __aexit__(self, *exc):
        return False


class _FakeWS:
    def __init__(self, release_event: asyncio.Event | None = None):
        self.sent: list[str] = []
        self._release_event = release_event

    async def send(self, data):
        self.sent.append(data)

    async def __aiter__(self):
        # 応答受信の無限ループ（実 WS の Update 配信を模す）
        if self._release_event is not None:
            await self._release_event.wait()
            return
        while True:
            await asyncio.sleep(0.05)
            yield "{}"


def _install_fake_websockets(monkeypatch, ws_obj, fail=False):
    mod = types.ModuleType("websockets")
    mod.connect_kwargs = []

    class LocalStub(_FakeConn):
        def __init__(self, url, **kwargs):
            mod.connect_kwargs.append(kwargs)
            if fail:
                raise ConnectionError("XSOverlay なし")
            super().__init__(ws_obj)

    mod.connect = LocalStub
    monkeypatch.setitem(sys.modules, "websockets", mod)
    return mod


def test_connect_send_and_stop(monkeypatch):
    ws = _FakeWS()
    mod = _install_fake_websockets(monkeypatch, ws)
    statuses: list[bool] = []
    connected_ev = threading.Event()

    def on_status(running: bool) -> None:
        statuses.append(running)
        if running:
            connected_ev.set()

    client = XSOverlayClient(reconnect_interval=0.05, on_status=on_status)
    client.start()
    assert connected_ev.wait(timeout=5.0)
    assert client.connected
    assert statuses == [True]
    assert mod.connect_kwargs[0]["proxy"] is None
    assert mod.connect_kwargs[0]["close_timeout"] == 0.5
    assert client.send_notification("テスト") is True
    payload = json.loads(ws.sent[0])
    assert payload["command"] == "SendNotification"
    json_data = json.loads(payload["jsonData"])
    assert json_data["audioPath"] == ""
    assert json_data["useBase64Icon"] is True
    assert base64.b64decode(json_data["icon"]) == asset_path("app_icon.png").read_bytes()
    t0 = time.monotonic()
    client.stop()
    # stop() は待受タスクをキャンセルし即終了（ハングしない。#3）
    assert time.monotonic() - t0 < 2.0
    assert statuses == [True, False]
    assert client.connected is False


def test_on_status_fires_only_on_change(monkeypatch):
    # 接続失敗の繰り返しで on_status(False) が重複発火しない（初期 False と区別しない）
    mod = _install_fake_websockets(monkeypatch, None, fail=True)
    failures = 0
    enough_failures = threading.Event()

    class _CountingFail(_FakeConn):
        def __init__(self, url, **kwargs):
            nonlocal failures
            failures += 1
            if failures >= 3:
                enough_failures.set()
            raise ConnectionError("XSOverlay なし")

    mod.connect = _CountingFail
    statuses: list[bool] = []
    client = XSOverlayClient(reconnect_interval=0.01, on_status=statuses.append)
    client.start()
    assert enough_failures.wait(timeout=5.0)
    client.stop()
    assert statuses == []
    assert client.connected is False


def test_reconnect(monkeypatch):
    ws = _FakeWS()
    mod = _install_fake_websockets(monkeypatch, ws)
    attempts = []

    class Retry(mod.connect):
        async def __aenter__(self):
            attempts.append(True)
            if len(attempts) == 1:
                raise ConnectionError
            return self.ws

    mod.connect = Retry
    connected_ev = threading.Event()
    client = XSOverlayClient(
        reconnect_interval=0.01,
        on_status=lambda running: connected_ev.set() if running else None,
    )
    client.start()
    try:
        assert connected_ev.wait(timeout=5.0)
        assert client.connected and len(attempts) == 2
    finally:
        client.stop()


def test_send_when_not_connected_returns_false():
    client = XSOverlayClient()
    # start() しない（未接続）: send は False を返し待たない
    assert client.send_notification("t") is False


def test_send_notification_icon_loader_fallback_and_disable(monkeypatch):
    ws = _FakeWS()
    _install_fake_websockets(monkeypatch, ws)

    def broken_loader():
        raise OSError("missing icon")

    for loader_or_val in (
        {"icon_loader": broken_loader},
        {"icon_loader": lambda: None},
        {"icon_loader": lambda: "data:image/png;base64,AAAA"},
        {"icon_base64": ""},
    ):
        ws.sent.clear()
        connected_ev = threading.Event()
        client = XSOverlayClient(
            reconnect_interval=0.01,
            on_status=lambda running, ev=connected_ev: ev.set() if running else None,
            **loader_or_val,  # type: ignore[arg-type]
        )
        client.start()
        try:
            assert connected_ev.wait(timeout=5.0)
            assert client.connected
            assert client.send_notification("通知") is True
            msg = json.loads(ws.sent[0])
            data = json.loads(msg["jsonData"])
            assert data["title"] == "通知"
            assert data["audioPath"] == ""
            assert "useBase64Icon" not in data
            assert "icon" not in data
        finally:
            client.stop()


def test_stop_unstarted_closes_loop_and_survives_status_callback_error(monkeypatch):
    unstarted = XSOverlayClient()
    unstarted.stop()
    assert unstarted._loop.is_closed()

    send_entered = threading.Event()

    class _SlowSendWS(_FakeWS):
        async def send(self, data):
            send_entered.set()
            await asyncio.sleep(10.0)

    ws = _SlowSendWS()
    _install_fake_websockets(monkeypatch, ws)
    status_called = threading.Event()

    def bad_status(_connected):
        status_called.set()
        raise RuntimeError("callback boom")

    client = XSOverlayClient(reconnect_interval=0.05, on_status=bad_status)
    client.start()
    try:
        assert status_called.wait(timeout=5.0)
        assert client.connected

        send_done = threading.Event()
        result_box: list[bool] = []

        def sender():
            result_box.append(client.send_notification("slow"))
            send_done.set()

        threading.Thread(target=sender, daemon=True).start()
        assert send_entered.wait(timeout=5.0)
        t0 = time.monotonic()
        client.stop()
        assert time.monotonic() - t0 < 2.0
        assert send_done.wait(timeout=2.0)
        assert result_box == [False]
    finally:
        client.stop()



def test_long_backoff_stop_disconnect_recovery_send_error_and_real_redirect_block(monkeypatch):
    import socket

    # 1. 長い reconnect_interval (10秒) の失敗待機中でも stop() は即時終了する
    mod = _install_fake_websockets(monkeypatch, None, fail=True)
    connect_attempted = threading.Event()

    class _SignalFail(_FakeConn):
        def __init__(self, url, **kwargs):
            connect_attempted.set()
            raise ConnectionError("XSOverlay なし")

    mod.connect = _SignalFail
    slow_client = XSOverlayClient(reconnect_interval=10.0)
    slow_client.start()
    assert connect_attempted.wait(timeout=5.0)
    t0 = time.monotonic()
    slow_client.stop()
    assert time.monotonic() - t0 < 1.5

    # 2. セッション中の切断→復帰と ws.send 例外時の False 返却
    class _DropThenRecoverWS(_FakeWS):
        def __init__(self, drop_once: bool):
            super().__init__()
            self.drop_once = drop_once

        async def send(self, data):
            raise RuntimeError("send failed")

        async def __aiter__(self):
            if self.drop_once:
                return
            while True:
                await asyncio.sleep(0.05)
                yield "{}"

    ws_drop = _DropThenRecoverWS(drop_once=True)
    ws_ok = _DropThenRecoverWS(drop_once=False)
    mod = _install_fake_websockets(monkeypatch, ws_drop)
    conns = iter([ws_drop, ws_ok])

    class _SeqConn(mod.connect):
        def __init__(self, url, **kwargs):
            super().__init__(url, **kwargs)
            self.ws = next(conns)

    mod.connect = _SeqConn
    statuses: list[bool] = []
    recovered_ev = threading.Event()

    def record_status(running: bool) -> None:
        statuses.append(running)
        if statuses == [True, False, True]:
            recovered_ev.set()

    rec_client = XSOverlayClient(reconnect_interval=0.01, on_status=record_status)
    rec_client.start()
    try:
        assert recovered_ev.wait(timeout=5.0)
        assert statuses == [True, False, True]
        assert rec_client.send_notification("boom") is False
    finally:
        rec_client.stop()

    # 3. 実 websockets ライブラリに対して 302 リダイレクトが遮断されること
    monkeypatch.delitem(sys.modules, "websockets", raising=False)
    import base64 as _b64
    import hashlib as _hashlib

    dest_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    dest_srv.bind(("127.0.0.1", 0))
    dest_srv.listen(2)
    dest_port = dest_srv.getsockname()[1]
    dest_hits: list[bytes] = []
    dest_stop = threading.Event()

    def serve_dest():
        dest_srv.settimeout(0.1)
        try:
            while not dest_stop.is_set():
                try:
                    conn, _ = dest_srv.accept()
                except TimeoutError:
                    continue
                req = conn.recv(2048)
                dest_hits.append(req)
                # 有効な WebSocket ハンドシェイクを返し、リダイレクト追従時は接続成功する構成にする
                key_line = next((ln for ln in req.decode("ascii", "ignore").split("\r\n") if ln.lower().startswith("sec-websocket-key:")), "")
                ws_key = key_line.split(":", 1)[1].strip() if ":" in key_line else ""
                accept_val = _b64.b64encode(_hashlib.sha1((ws_key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
                conn.sendall(
                    (
                        "HTTP/1.1 101 Switching Protocols\r\n"
                        "Upgrade: websocket\r\n"
                        "Connection: Upgrade\r\n"
                        f"Sec-WebSocket-Accept: {accept_val}\r\n\r\n"
                    ).encode("ascii")
                )
                time.sleep(0.1)
                conn.close()
        except OSError:
            pass
        finally:
            dest_srv.close()

    dest_th = threading.Thread(target=serve_dest, daemon=True)
    dest_th.start()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(2)
    port = srv.getsockname()[1]
    hits: list[bytes] = []

    def serve():
        srv.settimeout(2.0)
        try:
            conn, _ = srv.accept()
            hits.append(conn.recv(1024))
            conn.sendall(
                f"HTTP/1.1 302 Found\r\nLocation: ws://127.0.0.1:{dest_port}/\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode("ascii")
            )
            conn.close()
        except OSError:
            pass
        finally:
            srv.close()

    th = threading.Thread(target=serve, daemon=True)
    th.start()
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, p, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("127.0.0.1", int(p)))],
    )
    real_client = XSOverlayClient(url=f"ws://127.0.0.1:{port}/", reconnect_interval=5.0)
    real_client.start()
    try:
        th.join(timeout=2.0)
        time.sleep(0.2)
        assert len(hits) == 1
        assert dest_hits == []
        assert real_client.connected is False
    finally:
        real_client.stop()
        dest_stop.set()
        dest_th.join(timeout=2.0)
