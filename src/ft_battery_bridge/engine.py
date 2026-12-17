"""サンプリングエンジン（注入可能な clock/fetch で隔離検証できる）。

XSOverlay 稼働時: 30秒取得・15秒表示更新・75秒失効。
取得失敗時は最後の値を失効まで保持し、状態のみ failed を示す（消失の断定しない）。

ホスト選択（自動）:
1. Baballonia LocalSettings.json の LastOpenedFaceCamera から抽出
2. 前回MDNS名前解決失敗時は検証済み保存IPへフォールバック
3. 検出失敗時も検証済み保存IPへフォールバック
手動指定ホストは自動検出より先に尊重する。

成功取得した機器IP（残量抽出成功）を「検証済み最終IP」としてローカルだけに記憶する。
MDNS設定名・名前解決結果・IP一致状態は別々に snapshot へ記録する。
"""
from __future__ import annotations

import ipaddress
import time
from dataclasses import dataclass
from typing import Callable

from .fetch import FetchError, fetch_prefix
from .mdns import resolve_name
from .notify import SettingsNameNotifier, ThresholdNotifier
from .soc import extract

STATE_UNSET = "unset"
STATE_OK = "ok"
STATE_FAILED = "failed"
STATE_EXPIRED = "expired"

IP_MATCH = "match"
IP_MISMATCH = "mismatch"
IP_UNKNOWN = "unknown"

FetchFn = Callable[[str, int], bytes]
DetectFn = Callable[[], str | None]
ResolveFn = Callable[[str], str | None]
SaveIpFn = Callable[[str], None]
LoadIpFn = Callable[[], str | None]


@dataclass
class BatterySnapshot:
    soc: int | None
    version: str | None
    last_success: float | None
    state: str
    error: str | None = None
    notification_level: int | None = None
    mdns_name: str | None = None      # None=マーカー欠落, ""=空名
    resolved_ip: str | None = None    # 名前解決結果（失敗は None）
    resolve_failed: bool = False      # 設定名ありかつ解決失敗
    ip_match: str = IP_UNKNOWN        # match / mismatch / unknown
    verified_ip: str | None = None    # ローカル記憶の検証済み最終IP
    settings_alert: bool = False      # FW変更+設定名空/変更の1回通知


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
        settings_notifier: SettingsNameNotifier | None = None,
        mdns_resolve: ResolveFn | None = None,
        save_verified: SaveIpFn | None = None,
        load_verified: LoadIpFn | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._detect_fn = detect_fn
        self._fetch_fn = fetch_fn or (lambda h, p: fetch_prefix(h, p))
        self._clock = clock or time.monotonic
        self.fetch_interval = fetch_interval
        self.expire_seconds = expire_seconds
        self.notifier = notifier
        self.settings_notifier = settings_notifier
        self._mdns_resolve = mdns_resolve or resolve_name
        self._save_verified = save_verified
        self._verified_ip: str | None = load_verified() if load_verified else None
        self._last_fetch: float | None = None
        self._last_success: float | None = None
        self._soc: int | None = None
        self._version: str | None = None
        self._mdns_name: str | None = None
        self._resolved_ip: str | None = None
        self._resolve_failed = False
        self._ip_match = IP_UNKNOWN
        self._last_error: str | None = None

    def set_target(self, host: str) -> None:
        """手動指定ホストの変更（IP変更対応）。"""
        self._host = host

    def _current_host(self) -> str | None:
        if self._host:
            return self._host  # 手動指定を尊重
        # 自動: 前回MDNS名前解決失敗時は保存IPへフォールバック（再スキャンしない）
        if self._resolve_failed and self._verified_ip:
            return self._verified_ip
        detected = self._detect_fn() if self._detect_fn is not None else None
        if detected:
            return detected
        if self._verified_ip:
            return self._verified_ip  # 検出失敗時も保存IPへ
        return None

    @staticmethod
    def _ip_literal(host: str) -> str | None:
        try:
            return str(ipaddress.ip_address(host))
        except ValueError:
            return None

    def tick(self, now: float | None = None) -> BatterySnapshot:
        now = now if now is not None else self._clock()
        host = self._current_host()
        if host is None:
            return BatterySnapshot(None, None, self._last_success, STATE_UNSET)

        if self._last_fetch is None or now - self._last_fetch >= self.fetch_interval:
            self._last_fetch = now
            try:
                data = self._fetch_fn(host, self._port)
                soc, ver, mdns = extract(data)
                self._soc = soc
                self._version = ver
                self._mdns_name = mdns
                self._last_success = now
                self._last_error = None

                # MDNS設定名の名前解決とIP一致状態（別々に記録）
                if mdns:
                    resolved = self._mdns_resolve(mdns)
                    self._resolved_ip = resolved
                    self._resolve_failed = resolved is None
                    fetched = self._ip_literal(host)
                    if resolved and fetched:
                        self._ip_match = IP_MATCH if resolved == fetched else IP_MISMATCH
                    else:
                        self._ip_match = IP_UNKNOWN
                else:
                    self._resolved_ip = None
                    self._resolve_failed = False
                    self._ip_match = IP_UNKNOWN

                # 検証済み最終IP: 残量抽出に成功した取得先IPのみローカル記憶
                if soc is not None:
                    ip = self._ip_literal(host)
                    if ip:
                        self._verified_ip = ip
                        if self._save_verified is not None:
                            self._save_verified(ip)

                alert = False
                if self.settings_notifier is not None:
                    alert = self.settings_notifier.on_sample(ver, mdns)
                level = None
                if soc is not None and self.notifier is not None:
                    level = self.notifier.on_sample(soc)
                return self._snapshot(now, level, alert)
            except FetchError as exc:
                self._last_error = str(exc)
                # 最後の値は失効まで保持。失敗を「消失」と断定しない
                if self._last_success is None:
                    return BatterySnapshot(
                        None, None, None, STATE_FAILED, str(exc),
                        verified_ip=self._verified_ip,
                    )

        return self._snapshot(now, None, False)

    def _snapshot(self, now: float, level: int | None, alert: bool) -> BatterySnapshot:
        state = STATE_OK
        if self._last_error is not None:
            state = STATE_FAILED
        if self._last_success is not None and now - self._last_success > self.expire_seconds:
            state = STATE_EXPIRED
            soc_display, version = None, None
        else:
            soc_display, version = self._soc, self._version
        return BatterySnapshot(
            soc_display, version, self._last_success, state, self._last_error, level,
            mdns_name=self._mdns_name, resolved_ip=self._resolved_ip,
            resolve_failed=self._resolve_failed, ip_match=self._ip_match,
            verified_ip=self._verified_ip, settings_alert=alert,
        )
