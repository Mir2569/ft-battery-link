import asyncio
import json
import sys
import time
import types

from ft_battery_bridge.xsoverlay import XSOverlayClient, build_notification_message


def test_envelope_matches_official_docs():
    msg = build_notification_message("FTBatteryBridge", "残量20%以下", timeout=5)
    assert msg["sender"] == "FTBatteryBridge"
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
    msg2 = build_notification_message("app", "t", silent=False)
    assert json.loads(msg2["jsonData"])["audioPath"] == "default"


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
