"""サンプリングエンジン（注入可能な clock/fetch で隔離検証できる）。

XSOverlay 稼働時: 30秒取得・15秒表示更新・75秒失効。
取得失敗時は最後の値を失効まで保持し、状態のみ failed を示す。
通知発火は成功サンプルに対して閾値状態機械で行う。
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from .fetch import FetchError, fetch_prefix
from .notify import ThresholdNotifier
from .soc import extract

STATE_UNSET = "unset"
STATE_OK = "ok"
STATE_FAILED = "failed"
STATE_EXPIRED = "expired"

FetchFn = Callable[[str, int], bytes]
DetectFn = Callable[[], str | None]


@dataclass
class BatterySnapshot:
    soc: int | None
    version: str | None
    last_success: float | None
    state: str
    error: str | None = None
    notification_level: int | None = None


class BatteryMonitor:
    def __init__(
        self,
        *,
        host: str = "",
        port: int = 80,
        detect_fn: DetectFn | None = None,
        fetch_fn: FetchFn | None = None,
        clock: Callable[[], float] | None = None,
        fetch_interval: float = 30,
        expire_seconds: float = 75,
        notifier: ThresholdNotifier | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._detect_fn = detect_fn
        self._fetch_fn = fetch_fn or (lambda h, p: fetch_prefix(h, p))
        self._clock = clock or time.monotonic
        self.fetch_interval = fetch_interval
        self.expire_seconds = expire_seconds
        self.notifier = notifier
        self._detected_host: str | None = None
        self._last_fetch: float | None = None
        self._last_success: float | None = None
        self._soc: int | None = None
        self._version: str | None = None
        self._last_error: str | None = None

    def set_target(self, host: str) -> None:
        """手動指定ホストの変更（IP変更対応）。"""
        self._host = host
        self._detected_host = None

    def _current_host(self, now: float) -> str | None:
        if self._host:
            return self._host
        # 自動検出: 結果をキャッシュし、取得失敗時（接続先変更の可能性）に再検出する
        if self._detected_host is None or self._last_error is not None:
            if self._detect_fn is None:
                return None
            self._detected_host = self._detect_fn()
        return self._detected_host

    def tick(self, now: float | None = None) -> BatterySnapshot:
        now = now if now is not None else self._clock()
        host = self._current_host(now)
        if host is None:
            return BatterySnapshot(None, None, self._last_success, STATE_UNSET)

        if self._last_fetch is None or now - self._last_fetch >= self.fetch_interval:
            self._last_fetch = now
            try:
                data = self._fetch_fn(host, self._port)
                soc, ver = extract(data)
                self._soc = soc
                self._version = ver
                self._last_success = now
                self._last_error = None
                if soc is not None and self.notifier is not None:
                    level = self.notifier.on_sample(soc)
                    return BatterySnapshot(
                        soc, ver, self._last_success, STATE_OK, None, level
                    )
            except FetchError as exc:
                self._last_error = str(exc)
                # 最後の値は失効まで保持
                if self._last_success is None:
                    return BatterySnapshot(None, None, None, STATE_FAILED, str(exc))

        state = STATE_OK
        if self._last_error is not None:
            state = STATE_FAILED
        if self._last_success is not None and now - self._last_success > self.expire_seconds:
            state = STATE_EXPIRED
            soc_display, version = None, None
        else:
            soc_display, version = self._soc, self._version
        return BatterySnapshot(soc_display, version, self._last_success, state, self._last_error)
