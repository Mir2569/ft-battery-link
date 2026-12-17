"""XSOverlay 公式 WebSocket API クライアント。

一次資料（2026-12-17 確認）:
  https://xsoverlay.vercel.app/Developer/websocket-api/overview
  ws://localhost:42070/?client=<app名>
  envelope: {sender, target:"xsoverlay", command, jsonData(JSON文字列), rawData}
  SendNotification: audioPath を空にすると無音（"Empty is silent."）

手首の電池一覧へのカスタム項目追加コマンドは開発者資料で確認できていない
ため保留（docs/investigation.md）。本クライアントは通知のみ使用する。
"""
from __future__ import annotations

import asyncio
import json
import threading
from typing import Any


def build_notification_message(
    sender: str,
    title: str,
    content: str = "",
    timeout: float = 5.0,
    silent: bool = True,
) -> dict[str, Any]:
    """SendNotification の envelope を作る（純関数・テスト対象）。

    jsonData は JSON 文字列であること（資料原文:
    "jsonData is a string containing JSON, not a nested object."）。
    """
    json_data = {
        "title": title,
        "content": content,
        "timeout": timeout,
        # 資料: audioPath 既定 "" = 無音
        "audioPath": "" if silent else "default",
    }
    return {
        "sender": sender,
        "target": "xsoverlay",
        "command": "SendNotification",
        "jsonData": json.dumps(json_data, ensure_ascii=False),
        "rawData": None,
    }


class XSOverlayClient:
    """XSOverlay WebSocket への接続維持（再接続・稼働状態通知）。

    接続スレッドを持ち、send はスレッドセーフ。
    稼働状態変化で on_status 回调（True=稼働/接続, False=停止）を呼ぶ。
    """

    def __init__(
        self,
        url: str = "ws://localhost:42070/?client=FTBatteryBridge",
        sender: str = "FTBatteryBridge",
        reconnect_interval: float = 10.0,
        on_status=None,
    ) -> None:
        self.url = url
        self.sender = sender
        self.reconnect_interval = reconnect_interval
        self.on_status = on_status
        self._loop = asyncio.new_event_loop()
        self._thread: threading.Thread | None = None
        self._ws: Any = None
        self._connected = False
        self._lock = threading.Lock()
        self._stop = threading.Event()

    @property
    def connected(self) -> bool:
        with self._lock:
            return self._connected

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def _set_connected(self, value: bool) -> None:
        with self._lock:
            self._connected = value
        if self.on_status is not None:
            self.on_status(value)

    def _run(self) -> None:
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._connect_forever())
        except Exception:
            pass
        finally:
            self._loop.close()

    async def _connect_forever(self) -> None:
        import websockets

        while not self._stop.is_set():
            try:
                async with websockets.connect(self.url) as ws:
                    self._ws = ws
                    self._set_connected(True)
                    # 応答(Update…)を消費し続け、閉則再接続
                    async for _ in ws:
                        pass
            except Exception:
                pass
            finally:
                self._ws = None
                self._set_connected(False)
            if self._stop.is_set():
                break
            await asyncio.sleep(self.reconnect_interval)

    def send_notification(
        self, title: str, content: str = "", timeout: float = 5.0, silent: bool = True
    ) -> bool:
        """接続中なら通知を送り True。未接続なら False（休止扱い）。"""
        if not self.connected:
            return False
        message = build_notification_message(self.sender, title, content, timeout, silent)
        try:
            future = asyncio.run_coroutine_threadsafe(
                self._ws.send(json.dumps(message, ensure_ascii=False)), self._loop
            )
            future.result(timeout=5)
            return True
        except Exception:
            return False
