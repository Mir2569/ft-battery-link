"""XSOverlay 公式 WebSocket API クライアント。

一次資料（2026-12-17 確認）:
  https://xsoverlay.vercel.app/Developer/websocket-api/overview
  ws://localhost:42070/?client=<app名>
  envelope: {sender, target:"xsoverlay", command, jsonData(JSON文字列), rawData}
  SendNotification: audioPath を空にすると無音（"Empty is silent."）

WebSocket API には手首の電池一覧へ項目を追加するコマンドがないため
（docs/investigation.md）、本クライアントは通知送信のみを担当する
（手首の電池一覧は openvr_bridge と同梱 SteamVR ドライバーで提供する）。
"""
from __future__ import annotations

import asyncio
import base64
import json
import threading
from typing import Any, Callable

from .config import _is_loopback_ws_url
from .icons import load_app_icon_base64


def _normalize_icon_base64(value: object) -> str | None:
    """raw Base64 文字列を検証・正規化する（不正値や data URI は安全に None 扱い）。"""
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    try:
        decoded = base64.b64decode(cleaned.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError):
        return None
    if not decoded:
        return None
    return cleaned


def build_notification_message(
    sender: str,
    title: str,
    content: str = "",
    timeout: float = 5.0,
    silent: bool = True,
    icon_base64: str | None = None,
) -> dict[str, Any]:
    """SendNotification の envelope を作る（純関数・テスト対象）。

    jsonData は JSON 文字列であること（資料原文:
    "jsonData is a string containing JSON, not a nested object."）。
    icon_base64 が有効な raw Base64 文字列のときのみ useBase64Icon / icon を設定する。
    """
    json_data: dict[str, Any] = {
        "title": title,
        "content": content,
        "timeout": timeout,
        # 資料: audioPath 既定 "" = 無音
        "audioPath": "" if silent else "default",
    }
    normalized_icon = _normalize_icon_base64(icon_base64)
    if normalized_icon is not None:
        json_data["useBase64Icon"] = True
        json_data["icon"] = normalized_icon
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
        url: str = "ws://localhost:42070/?client=FTBatteryLink",
        sender: str = "FTBatteryLink",
        reconnect_interval: float = 10.0,
        on_status=None,
        icon_base64: str | None = None,
        icon_loader: Callable[[], str | None] | None = None,
    ) -> None:
        if not _is_loopback_ws_url(url):
            raise ValueError("ループバック接続のみ使用できます")
        self.url = url
        self.sender = sender
        self.reconnect_interval = reconnect_interval
        self.on_status = on_status
        self._icon_base64 = icon_base64
        self._icon_loader = icon_loader
        self._cached_icon: str | None = None
        self._icon_loaded = False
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
        with self._lock:
            if self._thread is not None or self._stop.is_set():
                return
            self._thread = threading.Thread(target=self._run, daemon=True)
            thread = self._thread
        thread.start()

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            thread = self._thread
            loop = self._loop
        if thread is None:
            if not loop.is_closed():
                loop.close()
            return
        # 接続待受（async for）や再接続 sleep 中・送信中タスクを全てキャンセルして
        # ループを即時終了させる。キャンセルしなければ join はブロックする。
        if loop.is_running():
            try:
                loop.call_soon_threadsafe(self._cancel_all_tasks)
            except RuntimeError:
                pass
        thread.join(timeout=2)

    def _cancel_all_tasks(self) -> None:
        for task in asyncio.all_tasks(self._loop):
            if not task.done():
                task.cancel()

    def _set_connected(self, value: bool) -> None:
        with self._lock:
            changed = self._connected != value
            self._connected = value
        if changed and self.on_status is not None:
            try:
                self.on_status(value)
            except Exception:
                pass

    def _run(self) -> None:
        asyncio.set_event_loop(self._loop)
        try:
            self._task = self._loop.create_task(self._connect_forever())
            self._loop.run_until_complete(self._task)
        except (asyncio.CancelledError, Exception):
            pass
        finally:
            pending = [t for t in asyncio.all_tasks(self._loop) if not t.done()]
            for task in pending:
                task.cancel()
            if pending:
                try:
                    self._loop.run_until_complete(
                        asyncio.gather(*pending, return_exceptions=True)
                    )
                except Exception:
                    pass
            if not self._loop.is_closed():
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

    def _resolve_icon_base64(self) -> str | None:
        if self._icon_base64 is not None:
            return _normalize_icon_base64(self._icon_base64)
        with self._lock:
            if self._icon_loaded:
                return self._cached_icon
        loader = self._icon_loader or load_app_icon_base64
        try:
            loaded = loader()
        except Exception:
            loaded = None
        normalized = _normalize_icon_base64(loaded)
        with self._lock:
            self._cached_icon = normalized
            self._icon_loaded = True
        return normalized

    def send_notification(
        self,
        title: str,
        content: str = "",
        timeout: float = 5.0,
        silent: bool = True,
        icon_base64: str | None = None,
    ) -> bool:
        """接続中なら通知を送り True。未接続なら False（休止扱い）。

        _ws は _lock で保護する（切断時の None 代入との競合対策）。
        """
        with self._lock:
            ws = self._ws if self._connected else None
        if ws is None:
            return False
        resolved_icon = icon_base64 if icon_base64 is not None else self._resolve_icon_base64()
        message = build_notification_message(
            self.sender, title, content, timeout, silent, icon_base64=resolved_icon
        )
        coro = ws.send(json.dumps(message, ensure_ascii=False))
        try:
            future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        except Exception:
            coro.close()
            return False
        try:
            future.result(timeout=5)
            return True
        except Exception:
            future.cancel()
            return False
