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

from .config import _is_loopback_ws_url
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
    稼働状態が「変化したときのみ」on_status コールバック
    （True=稼働/接続, False=停止）を呼ぶ（再接続失敗ごとの重複発火しない）。
    stop() は待機中のタスクをキャンセルして即時終了させる（終了時ハング防止）。
    """

    def __init__(
        self,
        url: str = "ws://localhost:42070/?client=FTBatteryBridge",
        sender: str = "FTBatteryBridge",
        reconnect_interval: float = 10.0,
        on_status=None,
    ) -> None:
        if not _is_loopback_ws_url(url):
            raise ValueError("ループバック接続のみ使用できます")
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
        self._task: asyncio.Task | None = None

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
        if self._thread is None:
            return
        # 接続待受（async for）や再接続 sleep 中のタスクをキャンセルして
        # ループを即時終了させる。キャンセルしなければ join は最大
        # reconnect_interval 秒ブロックする。
        if self._loop.is_running():
            try:
                self._loop.call_soon_threadsafe(self._cancel_task)
            except RuntimeError:
                pass
        self._thread.join(timeout=2)

    def _cancel_task(self) -> None:
        if self._task is not None:
            self._task.cancel()

    def _set_connected(self, value: bool) -> None:
        with self._lock:
            changed = self._connected != value
            self._connected = value
        if changed and self.on_status is not None:
            self.on_status(value)

    def _run(self) -> None:
        asyncio.set_event_loop(self._loop)
        try:
            self._task = self._loop.create_task(self._connect_forever())
            self._loop.run_until_complete(self._task)
        except (asyncio.CancelledError, Exception):
            pass
        finally:
            self._loop.close()

    async def _connect_forever(self) -> None:
        import websockets

        class LocalConnection(websockets.connect):
            def process_redirect(self, exc):
                # ローカル接続から別のホストへの転送を禁止する
                return exc

        while not self._stop.is_set():
            try:
                async with LocalConnection(self.url, proxy=None, close_timeout=0.5) as ws:
                    with self._lock:
                        self._ws = ws
                    self._set_connected(True)
                    # 応答(Update…)を消費し続ける。接続が閉じれば再接続
                    async for _ in ws:
                        pass
            except asyncio.CancelledError:
                # stop() からのキャンセル: 再接続せず終了する
                break
            except Exception:
                pass
            finally:
                with self._lock:
                    self._ws = None
                self._set_connected(False)
            if self._stop.is_set():
                break
            await asyncio.sleep(self.reconnect_interval)

    def send_notification(
        self, title: str, content: str = "", timeout: float = 5.0, silent: bool = True
    ) -> bool:
        """接続中なら通知を送り True。未接続なら False（休止扱い）。

        _ws は _lock で保護する（切断時の None 代入との競合対策）。
        """
        with self._lock:
            ws = self._ws if self._connected else None
        if ws is None:
            return False
        message = build_notification_message(self.sender, title, content, timeout, silent)
        try:
            future = asyncio.run_coroutine_threadsafe(
                ws.send(json.dumps(message, ensure_ascii=False)), self._loop
            )
            future.result(timeout=5)
            return True
        except Exception:
            return False
