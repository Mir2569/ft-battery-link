import asyncio
import base64
import json
import sys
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
    def __init__(self):
        self.sent: list[str] = []

    async def send(self, data):
        self.sent.append(data)

    async def __aiter__(self):
        # 応答受信の無限ループ（実 WS の Update 配信を模す）
        while True:
            await asyncio.sleep(0.05)
            yield "{}"


def _install_fake_websockets(monkeypatch, ws_obj, fail=False):
    mod = types.ModuleType("websockets")
    class LocalStub(_FakeConn):
        def __init__(self, url, **kwargs):
            if fail:
                raise ConnectionError("XSOverlay なし")
            super().__init__(ws_obj)

    mod.connect = LocalStub
    monkeypatch.setitem(sys.modules, "websockets", mod)
    return mod


def test_connect_send_and_stop(monkeypatch):
    ws = _FakeWS()
    _install_fake_websockets(monkeypatch, ws)
    statuses: list[bool] = []
    client = XSOverlayClient(reconnect_interval=0.05, on_status=statuses.append)
    client.start()
    # 接続確認（スレッド起動待ち）
    for _ in range(40):
        if client.connected:
            break
        time.sleep(0.05)
    assert client.connected
    assert statuses == [True]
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
    _install_fake_websockets(monkeypatch, None, fail=True)
    statuses: list[bool] = []
    client = XSOverlayClient(reconnect_interval=0.05, on_status=statuses.append)
    client.start()
    time.sleep(0.3)  # 複数回の再接続失敗を通過させる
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
    client = XSOverlayClient(reconnect_interval=0.01)
    client.start()
    try:
        for _ in range(100):
            if client.connected:
                break
            time.sleep(0.01)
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
        client = XSOverlayClient(reconnect_interval=0.01, **loader_or_val)  # type: ignore[arg-type]
        client.start()
        try:
            for _ in range(40):
                if client.connected:
                    break
                time.sleep(0.02)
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

    class _SlowSendWS(_FakeWS):
        async def send(self, data):
            await asyncio.sleep(10.0)

    ws = _SlowSendWS()
    _install_fake_websockets(monkeypatch, ws)

    def bad_status(_connected):
        raise RuntimeError("callback boom")

    client = XSOverlayClient(reconnect_interval=0.05, on_status=bad_status)
    client.start()
    try:
        for _ in range(40):
            if client.connected:
                break
            time.sleep(0.02)
        assert client.connected

        import threading
        send_done = threading.Event()
        result_box: list[bool] = []

        def sender():
            result_box.append(client.send_notification("slow"))
            send_done.set()

        threading.Thread(target=sender, daemon=True).start()
        time.sleep(0.05)
        t0 = time.monotonic()
        client.stop()
        assert time.monotonic() - t0 < 2.0
        assert send_done.wait(timeout=2.0)
        assert result_box == [False]
    finally:
        client.stop()
