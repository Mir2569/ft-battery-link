"""サンプリングエンジン（注入可能な clock/fetch で隔離検証できる）。

常時サンプリング: 30秒取得・15秒表示更新・75秒失効（XSOverlay 停止中は通知のみ休止）。
取得失敗時は最後の値を失効まで保持し、状態のみ failed を示す（消失の断定しない）。

ホスト選択（自動）:
1. Baballonia LocalSettings.json の LastOpenedFaceCamera から抽出
2. 検出失敗時のみ検証済み保存IPへフォールバック（再起動後も有効）
名前解決失敗だけで検証済みIPへ固定しない（DHCPでIPが変われば検出結果を尊重する）。
手動指定ホストは自動検出より先に尊重する。

成功取得した接続先IP（残量抽出成功時の、実際に接続した LAN内 IPv4）を
「検証済み最終IP」としてローカルだけに記憶する。ホスト名接続でも接続IPを
fetch 側から受け取り記録する。MDNS設定名・名前解決結果・IP一致状態は
別々に snapshot へ記録する。

tick はロックで保護され、接続テスト用の test_fetch_now() は周期ガードを
バイパスして即時取得する（呼び出し側はワーカースレッドを使う）。
"""
from __future__ import annotations

import ipaddress
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from .state import is_lan_ip_literal
from .fetch import FetchError, fetch_prefix_with_ip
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

# fetch_fn は (data, 接続したIP) を返す。bytes を返す旧仕様も受理する
# （その場合は接続IP不明として扱う）
FetchFn = Callable[[str, int], tuple[bytes, str] | bytes]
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
    success_wall: datetime | None = None  # 最終成功の壁時計時刻（表示用。失敗中は更新しない）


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
        self.on_target_change: Callable[[], None] | None = None
        self._detected_host: str | None = None
        self._host = host
        self._port = port
        self._detect_fn = detect_fn
        self._fetch_fn = fetch_fn or (lambda h, p: fetch_prefix_with_ip(h, p))
        self._clock = clock or time.monotonic
        self.fetch_interval = fetch_interval
        self.expire_seconds = expire_seconds
        self.notifier = notifier
        self.settings_notifier = settings_notifier
        self._mdns_resolve = mdns_resolve or resolve_name
        self._save_verified = save_verified
        self._verified_ip: str | None = load_verified() if load_verified else None
        if not is_lan_ip_literal(self._verified_ip):
            self._verified_ip = None
        self._last_fetch: float | None = None
        self._last_success: float | None = None
        self._success_wall: datetime | None = None
        self._soc: int | None = None
        self._version: str | None = None
        self._mdns_name: str | None = None
        self._resolved_ip: str | None = None
        self._resolve_failed = False
        self._ip_match = IP_UNKNOWN
        self._last_error: str | None = None
        # tick と test_fetch_now を相互排他する（ポーラーとUIスレッドの同時呼び出し対策）
        self._lock = threading.Lock()
        # 通知状態機械（ThresholdNotifier / SettingsNameNotifier）専用の再入可能ロック。
        # ロック順序は常に self._lock -> self.notifier_lock（I/O中は保持しない）。
        self.notifier_lock = threading.RLock()

    def set_target(self, host: str) -> None:
        """手動指定ホストの変更（IP変更対応）。旧機器のキャッシュをクリアする。"""
        with self._lock:
            self._host = host
            self._detected_host = None
            self._clear_reading()

    def _clear_reading(self) -> None:
        with self.notifier_lock:
            if self.notifier is not None:
                self.notifier.reset()
            if self.settings_notifier is not None:
                self.settings_notifier.reset()
        self._verified_ip = None
        self._last_fetch = None
        self._soc = None
        self._version = None
        self._mdns_name = None
        self._resolved_ip = None
        self._resolve_failed = False
        self._ip_match = IP_UNKNOWN
        self._last_error = None
        self._last_success = None
        self._success_wall = None

    def clock_now(self) -> float:
        """エンジンと同じ時計の現在時刻を返す。"""
        return self._clock()

    def test_fetch_now(self) -> BatterySnapshot:
        """周期ガードをバイパスして即時取得する（接続テスト用）。

        呼び出し側は UI スレッドをブロックしないようワーカースレッドで使う。
        """
        with self._lock:
            self._last_fetch = None
            return self._tick_locked(self._clock())

    def tick(self, now: float | None = None) -> BatterySnapshot:
        with self._lock:
            return self._tick_locked(now if now is not None else self._clock())

    def _current_host(self) -> str | None:
        if self._host:
            return self._host  # 手動指定を尊重
        detected = self._detect_fn() if self._detect_fn is not None else None
        if detected:
            # 検証済みIPへの切り替えは同じ機器。未知の別名は安全側で再取得する。
            if (self._detected_host is not None
                    and detected.casefold() != self._detected_host.casefold()
                    and detected != self._verified_ip):
                self._clear_reading()
                if self.on_target_change:
                    self.on_target_change()
            self._detected_host = detected
            return detected
        # 検出失敗時のみ検証済みIPへフォールバック（名前解決失敗だけで固定しない）
        if self._verified_ip:
            if self._detected_host is None:
                self._detected_host = self._verified_ip
            return self._verified_ip
        return None

    @staticmethod
    def _ip_literal(host: str) -> str | None:
        try:
            return str(ipaddress.ip_address(host))
        except ValueError:
            return None

    def _tick_locked(self, now: float) -> BatterySnapshot:
        due = self._last_fetch is None or now - self._last_fetch >= self.fetch_interval
        if not due:
            if self._last_success is None and self._last_error is None:
                return BatterySnapshot(
                    None, None, self._last_success, STATE_UNSET, verified_ip=self._verified_ip
                )
            return self._snapshot(now, None, False)

        host = self._current_host()
        self._last_fetch = now
        if host is None:
            if self._last_success is not None:
                self._last_error = "接続先を検出できません"
                return self._snapshot(now, None, False)
            return BatterySnapshot(
                None, None, None, STATE_UNSET, verified_ip=self._verified_ip
            )

        try:
            result = self._fetch_fn(host, self._port)
            if isinstance(result, tuple):
                data, connected_ip = result
            else:
                data, connected_ip = result, None
            # 実際に接続したIP（fetch側が解決したLAN内IPv4）を優先する
            connected_ip = connected_ip or self._ip_literal(host)
            soc, ver, mdns = extract(data)

            if soc is None:
                # 残量マーカー欠落・範囲外は失敗サンプル扱い。
                # 最後の値・成功時刻・MDNS状態は更新しない（消失の断定しない）
                self._last_error = "残量未取得（マーカー欠落・範囲外。消失は断定しません）"
                return self._snapshot(now, None, False)

            self._soc = soc
            self._version = ver
            self._mdns_name = mdns
            self._last_success = now
            self._success_wall = datetime.now()
            self._last_error = None

            # MDNS設定名の名前解決とIP一致状態（別々に記録）
            if mdns:
                resolved = self._mdns_resolve(mdns)
                self._resolved_ip = resolved
                self._resolve_failed = resolved is None
                if resolved and connected_ip:
                    self._ip_match = IP_MATCH if resolved == connected_ip else IP_MISMATCH
                else:
                    self._ip_match = IP_UNKNOWN
            else:
                self._resolved_ip = None
                self._resolve_failed = False
                self._ip_match = IP_UNKNOWN

            # 検証済み最終IP: 残量抽出成功時の接続先IPのみローカル記憶
            if is_lan_ip_literal(connected_ip):
                self._verified_ip = connected_ip
                if self._save_verified is not None:
                    try:
                        self._save_verified(connected_ip)
                    except (OSError, ValueError):
                        pass  # 不正値は記憶しない（表示・フォールバックは継続）

            with self.notifier_lock:
                alert = False
                if self.settings_notifier is not None:
                    alert = self.settings_notifier.on_sample(ver, mdns)
                level = None
                if self.notifier is not None:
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
            success_wall=self._success_wall,
        )
