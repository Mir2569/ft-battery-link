"""tkinter GUI（日英）とトレイ常駐（pystray があれば optional）。

表示更新は display_interval（既定15秒）、取得は fetch_interval（既定30秒）、
失効は expire_seconds（既定75秒）。通知は XSOverlay 接続時のみ送信し、
停止中は閾値状態機械を休止する。
ワーカースレッド・pystrayスレッドの結果は Tk を直接触らず queue/Event 経由で
メインスレッド（_ui_tick）が適用する（スレッド安全性）。
"""
from __future__ import annotations

import queue
import threading
import time
import webbrowser
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import ttk

from .state import is_lan_ip_literal
from .discovery import parse_host
from .config import Settings, save_settings
from .engine import (
    BatteryMonitor,
    BatterySnapshot,
    IP_MATCH,
    IP_MISMATCH,
    IP_UNKNOWN,
    STATE_EXPIRED,
    STATE_FAILED,
    STATE_OK,
    STATE_UNSET,
)
from .fw import check_firmware, STATE_VERIFIED
from .i18n import t
from .local_http import (
    HTTP_ACTIVE,
    HTTP_CONFLICT,
    HTTP_DISABLED,
    HTTP_WAITING,
    LocalBatteryServer,
)
from .notify import ThresholdNotifier
from .soc import validate_soc
from .xsoverlay import XSOverlayClient

REGISTRY_DEFAULT = Path(__file__).parent / "data" / "fw_registry.json"

try:  # トレイは optional（失敗してもアプリ本体は動く）
    import pystray
    from PIL import Image, ImageDraw
    _TRAY_AVAILABLE = True
except ImportError:
    _TRAY_AVAILABLE = False


class App:
    def __init__(
        self,
        settings: Settings,
        monitor: BatteryMonitor,
        ws: XSOverlayClient,
        local_http: LocalBatteryServer | None = None,
    ) -> None:
        self.settings = settings
        self.monitor = monitor
        self.ws = ws
        self.local_http = local_http
        self.notifier: ThresholdNotifier = monitor.notifier  # type: ignore[assignment]

        self._snap_lock = threading.Lock()
        self._notifier_lock = threading.Lock()
        self._snapshot: BatterySnapshot | None = None
        self._commands = queue.Queue()
        self._fw_lock = threading.Lock()
        self._fw_pending: set[str] = set()
        self._tray_ready = threading.Event()
        self._target_pending = False
        self._stop = threading.Event()
        self._last_display = float("-inf")
        self._last_fw_check: datetime | None = None
        self._fw_notified: str | None = None  # 新版通知済みの版（同一版の再送抑止）

        # ワーカー/pystrayスレッド結果のマーシャリング（メインスレッドのみTkを触る）
        self._ui_events: queue.Queue = queue.Queue()
        self._want_show = threading.Event()
        self._want_quit = threading.Event()
        self._tray = None
        self._tray_soc: int | None = None

        self.root = tk.Tk()
        self.root.title(t(settings.language, "app_title"))
        self._build()
        # ウィンドウ閉じは終了ではなくトレイへ格納（トレイ常駐）
        self.root.protocol("WM_DELETE_WINDOW", self._hide_to_tray)

        # ws.start() は __main__ が App 生成後（on_status 登録後）に呼ぶ（起動レース防止）
        ws.on_status = self._on_ws_status
        if ws.connected and self.notifier is not None:
            self.notifier.resume()  # 初期接続済みなら休止状態を解除
        if self.local_http is not None:
            self.local_http.set_provider(self._shared_soc)
        threading.Thread(target=self._poller, daemon=True).start()
        self._ui_tick()

    def _shared_soc(self) -> int | None:
        """ローカルHTTP共有用の残量を返す（機器通信や通知は起こさない）。"""
        with self._snap_lock:
            pending = self._target_pending
            snap = self._snapshot
        if pending or snap is None or snap.soc is None or snap.last_success is None:
            return None
        if snap.state in (STATE_EXPIRED, STATE_UNSET):
            return None
        if self.monitor.clock_now() - snap.last_success > self.settings.expire_seconds:
            return None
        return validate_soc(snap.soc)

    def _local_http_status_text(self, lang: str) -> str:
        if self.local_http is None:
            return t(lang, "local_http_disabled")
        key = {
            HTTP_DISABLED: "local_http_disabled",
            HTTP_WAITING: "local_http_waiting",
            HTTP_ACTIVE: "local_http_active",
            HTTP_CONFLICT: "local_http_conflict",
        }.get(self.local_http.status(), "local_http_disabled")
        return t(lang, key)

    def _post(self, fn) -> None:
        """ワーカースレッドからメインスレッド適用予定の callable を投入する。"""
        self._ui_events.put(fn)

    # --- UI 構築 ---
    def _build(self) -> None:
        lang = self.settings.language
        pad = {"padx": 8, "pady": 4}

        self.progress = ttk.Progressbar(self.root, maximum=100, length=260)
        self.progress.grid(row=0, column=0, columnspan=4, sticky="we", **pad)
        self.battery_label = tk.Label(self.root, text=t(lang, "battery"))
        self.battery_label.grid(row=1, column=0, columnspan=4, **pad)

        self.conn_label = tk.Label(self.root, text=t(lang, "state_unset"))
        self.conn_label.grid(row=2, column=0, **pad)
        self.ws_label = tk.Label(self.root, text=t(lang, "xsoverlay_stopped"))
        self.ws_label.grid(row=2, column=1, **pad)
        self.wrist_label = tk.Label(self.root, text="")
        self.wrist_label.grid(row=2, column=2, **pad)
        # 言語切替（即時 UI。永続化は保存時）
        self.lang_button = tk.Button(self.root, text=t(lang, "button_language"),
                                     command=self.toggle_language)
        self.lang_button.grid(row=2, column=3, **pad)

        self.updated_label = tk.Label(self.root, text=t(lang, "last_update") + ": -")
        self.updated_label.grid(row=3, column=0, **pad)
        # MDNS設定名と名前解決結果は別々に表示（①）
        self.mdns_name_label = tk.Label(self.root, text=t(lang, "mdns_name") + ": -")
        self.mdns_name_label.grid(row=3, column=1, **pad)
        self.mdns_resolve_label = tk.Label(self.root, text=t(lang, "mdns_resolve_none"))
        self.mdns_resolve_label.grid(row=3, column=2, **pad)

        # IP一致状態と検証済みIP（ローカルのみ記憶。②）
        self.ip_match_label = tk.Label(self.root, text=t(lang, "ip_unknown"))
        self.ip_match_label.grid(row=4, column=0, **pad)
        self.verified_ip_label = tk.Label(self.root, text=t(lang, "verified_ip") + ": -")
        self.verified_ip_label.grid(row=4, column=1, **pad)
        # 検証済みIPで本体設定画面を開くボタン（④。LAN内 GET / のみ）
        self.settings_button = tk.Button(
            self.root, text=t(lang, "button_open_settings"), command=self.open_settings,
            state=tk.DISABLED,
        )
        self.settings_button.grid(row=4, column=2, **pad)

        self.fw_current = tk.Label(self.root, text=t(lang, "fw_current") + ": -")
        self.fw_current.grid(row=5, column=0, **pad)
        self.fw_latest = tk.Label(self.root, text=t(lang, "fw_latest") + ": -")
        self.fw_latest.grid(row=5, column=1, **pad)
        self.fw_verified = tk.Label(self.root, text=t(lang, "fw_verified_at") + ": -")
        self.fw_verified.grid(row=5, column=2, **pad)

        self.conn_btn = tk.Button(self.root, text=t(lang, "button_conn_test"),
                                  command=self.test_connection)
        self.conn_btn.grid(row=6, column=0, **pad)
        self.notify_btn = tk.Button(self.root, text=t(lang, "button_notify_test"),
                                    command=self.test_notification)
        self.notify_btn.grid(row=6, column=1, **pad)
        self.fw_btn = tk.Button(self.root, text=t(lang, "button_fw_check"),
                                command=self.fw_check)
        self.fw_btn.grid(row=6, column=2, **pad)

        self.thresholds_label = tk.Label(self.root, text=t(lang, "thresholds"))
        self.thresholds_label.grid(row=7, column=0, **pad)
        self.threshold_var = tk.StringVar(value=", ".join(str(x) for x in self.settings.thresholds))
        tk.Entry(self.root, textvariable=self.threshold_var, width=12).grid(row=7, column=1, **pad)
        # 手動ホスト（LAN内IP/ホスト名。空なら自動検出）
        self.device_host_label = tk.Label(self.root, text=t(lang, "device_host"))
        self.device_host_label.grid(row=7, column=2, **pad)
        self.host_var = tk.StringVar(value=self.settings.device_host)
        tk.Entry(self.root, textvariable=self.host_var, width=16).grid(row=7, column=3, **pad)

        self.auto_start_var = tk.BooleanVar(value=self.settings.auto_start)
        self.auto_start_cb = tk.Checkbutton(self.root, text=t(lang, "auto_start"),
                                            variable=self.auto_start_var)
        self.auto_start_cb.grid(row=8, column=0, **pad)
        self.fw_auto_var = tk.BooleanVar(value=self.settings.fw_auto_check)
        self.fw_auto_cb = tk.Checkbutton(self.root, text=t(lang, "fw_auto_check"),
                                         variable=self.fw_auto_var)
        self.fw_auto_cb.grid(row=8, column=1, **pad)
        # 保存ボタンは操作表記（settings_saved は完了メッセージ専用。①）
        self.save_btn = tk.Button(self.root, text=t(lang, "button_save"), command=self.save)
        self.save_btn.grid(row=8, column=2, **pad)

        self.local_http_var = tk.BooleanVar(value=self.settings.local_http_enabled)
        self.local_http_cb = tk.Checkbutton(
            self.root, text=t(lang, "local_http_enable"), variable=self.local_http_var
        )
        self.local_http_cb.grid(row=9, column=0, columnspan=2, sticky="w", **pad)
        self.local_http_label = tk.Label(self.root, text=self._local_http_status_text(lang))
        self.local_http_label.grid(row=9, column=2, columnspan=2, **pad)

        self.status_line = tk.Label(self.root, text="")
        self.status_line.grid(row=10, column=0, columnspan=4, **pad)

        # 診断（秘密情報を含みません。表示中の値から構成）
        self.diag_header_label = tk.Label(self.root, text=t(lang, "diag_header"))
        self.diag_header_label.grid(row=11, column=0, **pad)
        self.diag_line_label = tk.Label(self.root, text="-")
        self.diag_line_label.grid(row=11, column=1, columnspan=3, **pad)

        self._apply_language()

    def _apply_language(self) -> None:
        """言語切替時に静的ラベルを再適用する（動的ラベルは _ui_tick で更新）。"""
        lang = self.settings.language
        self.root.title(t(lang, "app_title"))
        self.battery_label.config(text=t(lang, "battery"))
        self.wrist_label.config(
            text=t(lang, "wrist_on") if self.settings.wrist_battery_display else t(lang, "wrist_hold")
        )
        self.thresholds_label.config(text=t(lang, "thresholds"))
        self.device_host_label.config(text=t(lang, "device_host"))
        self.auto_start_cb.config(text=t(lang, "auto_start"))
        self.fw_auto_cb.config(text=t(lang, "fw_auto_check"))
        self.conn_btn.config(text=t(lang, "button_conn_test"))
        self.notify_btn.config(text=t(lang, "button_notify_test"))
        self.fw_btn.config(text=t(lang, "button_fw_check"))
        self.save_btn.config(text=t(lang, "button_save"))
        self.lang_button.config(text=t(lang, "button_language"))
        self.settings_button.config(text=t(lang, "button_open_settings"))
        self.local_http_cb.config(text=t(lang, "local_http_enable"))
        self.local_http_label.config(text=self._local_http_status_text(lang))
        self.diag_header_label.config(text=t(lang, "diag_header"))

    def toggle_language(self) -> None:
        self.settings.language = "en" if self.settings.language == "ja" else "ja"
        self._apply_language()
        self._last_display = float("-inf")

    # --- 背景スレッド ---
    def _poller(self) -> None:
        while not self._stop.is_set():
            try:
                command = self._commands.get(timeout=1)
            except queue.Empty:
                command = None
            if self._stop.is_set():
                break
            if callable(command):
                command()
            testing = command == "test"
            snap = self.monitor.test_fetch_now() if testing else self.monitor.tick()
            with self._snap_lock:
                self._snapshot = snap
            if testing:
                self._post(lambda state=snap.state: self._show_test(state))
            if callable(command):
                self._post(self._target_applied)
            if snap.notification_level is not None:
                lang = self.settings.language
                ok = self.ws.send_notification(
                    t(lang, "notify_battery_low", level=snap.notification_level)
                )
                # 送信成功時のみ fired 確定。失敗（切断重なり）は未送信扱いで再提示
                with self._notifier_lock:
                    if ok:
                        self.notifier.confirm()
                    else:
                        self.notifier.rollback()
            if snap.settings_alert:  # FW更新+設定名空/変更は1回だけ復旧案内（⑤）
                ok = self.ws.send_notification(t(self.settings.language, "notify_settings_name_changed"))
                sn = self.monitor.settings_notifier
                if sn is not None:
                    if ok:
                        sn.confirm_alert()
                    else:
                        sn.cancel_alert()


    def _target_applied(self):
        with self._snap_lock:
            self._target_pending = False
        self.save_btn.config(state=tk.NORMAL)
        self._last_display = float("-inf")

    def _on_ws_status(self, running: bool) -> None:
        with self._notifier_lock:
            if self.notifier is not None:
                if running:
                    self.notifier.resume()
                else:
                    self.notifier.pause()  # 停止時休止、復帰時再開

    def _ui_tick(self) -> None:
        lang = self.settings.language
        # ワーカー/pystrayスレッドの結果をメインスレッドで適用する
        while True:
            try:
                fn = self._ui_events.get_nowait()
            except queue.Empty:
                break
            fn()
        if self._want_show.is_set():
            self._want_show.clear()
            self.root.deiconify()
            self.root.lift()
        if self._want_quit.is_set():
            self.root.quit()
            return

        with self._snap_lock:
            snap = self._snapshot
        now = time.monotonic()
        if not self._target_pending and snap is not None and now - self._last_display >= self.settings.display_interval_seconds:
            self._last_display = now
            if snap.soc is not None:
                # 失効前の保持残量（STATE_FAILED含む）も言語切替後に再描画する
                self.progress["value"] = snap.soc
                self.battery_label.config(
                    text=f"{t(lang, 'battery')}: {snap.soc}%"
                    + (f" (FW {snap.version})" if snap.version else "")
                )
            elif snap.soc is None:
                self.progress["value"] = 0
                self.battery_label.config(text=f"{t(lang, 'battery')}: -")
            state_text = {
                STATE_OK: t(lang, "state_ok"),
                STATE_FAILED: t(lang, "state_failed"),
                STATE_EXPIRED: t(lang, "state_expired"),
                STATE_UNSET: t(lang, "state_unset"),
            }[snap.state]
            self.conn_label.config(text=state_text)
            # 最終更新は成功時の壁時計時刻。失敗・失効中は最後の成功時刻のまま（誤上書きしない）
            self.fw_current.config(text=t(lang, "fw_current") + ": " + (snap.version or "-"))
            if snap.success_wall is None:
                self.updated_label.config(text=t(lang, "last_update") + ": -")
            else:
                wall = snap.success_wall
                self.updated_label.config(
                    text=t(lang, "last_update") + ": " + wall.strftime("%H:%M:%S")
                )
            # MDNS設定名・名前解決・IP一致を別々に更新（失敗は消失と断定しない）
            if snap.mdns_name is None:
                self.mdns_name_label.config(text=t(lang, "mdns_name") + ": " + t(lang, "mdns_name_missing"))
            elif snap.mdns_name == "":
                self.mdns_name_label.config(text=t(lang, "mdns_name") + ": " + t(lang, "mdns_name_empty"))
            else:
                self.mdns_name_label.config(text=t(lang, "mdns_name") + ": " + snap.mdns_name)
            if snap.mdns_name is None or snap.mdns_name == "":
                # 空名は「設定名なし」として表示（失敗とは区別。③）
                self.mdns_resolve_label.config(text=t(lang, "mdns_resolve_none"))
            elif snap.resolved_ip:
                self.mdns_resolve_label.config(text=t(lang, "mdns_resolve_ok", ip=snap.resolved_ip))
            else:
                self.mdns_resolve_label.config(text=t(lang, "mdns_resolve_failed"))
            ip_text = {
                IP_MATCH: t(lang, "ip_match"),
                IP_MISMATCH: t(lang, "ip_mismatch"),
                IP_UNKNOWN: t(lang, "ip_unknown"),
            }[snap.ip_match]
            self.ip_match_label.config(text=ip_text)
            self.verified_ip_label.config(
                text=t(lang, "verified_ip") + ": " + (snap.verified_ip or "-")
            )
            self.settings_button.config(
                state=tk.NORMAL if snap.verified_ip else tk.DISABLED
            )
            # 診断行（表示中の値のみ。秘密情報・生秘値を含めない）
            self.diag_line_label.config(text=" | ".join([
                state_text,
                t(lang, "xsoverlay_running" if self.ws.connected else "xsoverlay_stopped"),
                ip_text,
                self._local_http_status_text(lang),
            ]))
            # トレイ残量更新（メインスレッド経路。最終socの変化時のみ）
            if self._tray is not None and self._tray.visible and snap.soc != self._tray_soc:
                self._tray_soc = snap.soc
                self._tray.icon = self._tray_image(snap.soc)
        self.ws_label.config(
            text=t(lang, "xsoverlay_running" if self.ws.connected else "xsoverlay_stopped")
        )
        self.local_http_label.config(text=self._local_http_status_text(lang))
        # 任意の24時間ごとFW確認（既定OFF。未取得版の初回空振りは行わず、時刻も記録しない）
        if self.settings.fw_auto_check and not self._target_pending:
            current = snap.version if snap is not None else None
            if current is not None:
                now_dt = datetime.now()
                if (
                    self._last_fw_check is None
                    or (now_dt - self._last_fw_check).total_seconds()
                    >= self.settings.fw_check_interval_hours * 3600
                ):
                    self._last_fw_check = now_dt
                    self._fw_check_worker(current)
        self.root.after(1000, self._ui_tick)

    # --- アクション（UIスレッドで同期I/Oしない。ワーカースレッド＋queue適用） ---
    def test_connection(self) -> None:
        self.conn_btn.config(state=tk.DISABLED)
        self._commands.put("test")

    def _show_test(self, state: str) -> None:
        self.conn_btn.config(state=tk.NORMAL)
        self._last_display = float("-inf")
        self.status_line.config(text=t(self.settings.language, "state_" + state))

    def test_notification(self) -> None:
        lang = self.settings.language

        def worker() -> None:
            ok = self.ws.send_notification(t(lang, "button_notify_test"))
            self._post(lambda: self.status_line.config(
                text=t(lang, "xsoverlay_running" if ok else "xsoverlay_stopped")
            ))

        threading.Thread(target=worker, daemon=True).start()

    def open_settings(self) -> None:
        """検証済みIPの本体設定画面（機器ルートページ）を開く。/ota は使わない。"""
        lang = self.settings.language
        with self._snap_lock:
            snap = self._snapshot
        ip = snap.verified_ip if snap else None
        if self._target_pending or not is_lan_ip_literal(ip):
            self.status_line.config(text=t(lang, "settings_no_verified"))
            return
        url = f"http://{ip}:{self.settings.device_port}/"
        if not webbrowser.open(url):
            self.status_line.config(text=t(lang, "settings_no_verified"))

    def fw_check(self) -> None:
        lang = self.settings.language
        with self._snap_lock:
            current = self._snapshot.version if self._snapshot else None
        self._fw_check_worker(current, lang)

    def _fw_check_worker(self, current: str | None, lang: str | None = None) -> None:
        lang = lang or self.settings.language

        def worker() -> None:
            result = check_firmware(current, Path(self.settings.fw_registry_path or REGISTRY_DEFAULT))
            if result.state == STATE_VERIFIED and result.newer:
                latest = result.latest or "?"
                with self._fw_lock:
                    send = latest != self._fw_notified and latest not in self._fw_pending
                    if send:
                        self._fw_pending.add(latest)
                if send:
                    ok = False
                    try:
                        ok = self.ws.send_notification(t(lang, "notify_fw_new", version=latest))
                    finally:
                        with self._fw_lock:
                            self._fw_pending.discard(latest)
                            if ok:
                                self._fw_notified = latest
            self._post(lambda: self._apply_fw_result(lang, result))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_fw_result(self, lang: str, result) -> None:
        current = None
        with self._snap_lock:
            snap = self._snapshot
        current = snap.version if snap else None
        self.fw_current.config(text=t(lang, "fw_current") + ": " + (current or "-"))
        if result.state == STATE_VERIFIED:
            self.fw_latest.config(text=t(lang, "fw_latest") + ": " + (result.latest or "-"))
            self.fw_verified.config(text=t(lang, "fw_verified_at") + ": " + (result.verified_at or "-"))
        else:
            reason = result.reason or t(lang, "fw_none_registered")
            self.fw_latest.config(text=t(lang, "fw_cannot_verify") + f" ({reason})")
            self.fw_verified.config(text=t(lang, "fw_verified_at") + ": -")

    def save(self) -> None:
        lang = self.settings.language
        raw = self.threshold_var.get()  # StringVar に .value は無い。get() を使う（①）
        try:
            thresholds = tuple(int(x.strip()) for x in raw.split(","))
        except ValueError:
            self.status_line.config(text=t(lang, "save_error"))  # 保存中断してエラー表示
            return
        if not thresholds or any(v < 0 or v >= 100 for v in thresholds):
            self.status_line.config(text=t(lang, "save_error"))
            return
        host = self.host_var.get().strip()
        if host and parse_host(host) != host:
            self.status_line.config(text=t(lang, "host_error"))
            return
        old_host = self.settings.device_host
        # GUIで変更していない設定項目（周期・検出・WS URL等）を保持する
        s = Settings(**{
            **asdict(self.settings),
            "language": lang,
            "thresholds": thresholds,
            "device_host": host,
            "auto_start": self.auto_start_var.get(),
            "fw_auto_check": self.fw_auto_var.get(),
            "local_http_enabled": self.local_http_var.get(),
        }).validated()  # 不正値は既定へ正規化してから使用（①）
        try:
            save_settings(s)
        except (OSError, ValueError):
            self.status_line.config(text=t(lang, "write_error"))
            return
        previous = self.settings
        self.threshold_var.set(", ".join(map(str, s.thresholds)))
        from .auto_start import disable, enable

        registered = enable() if s.auto_start else disable()
        if not registered and s.auto_start:
            # 自動起動の登録に失敗した場合は有効状態を保存し直してチェックも戻す
            s.auto_start = False
            self.auto_start_var.set(False)
            try:
                save_settings(s)
            except (OSError, ValueError):
                pass
        self.settings = s
        changed = s.device_host != old_host
        if changed:
            self.settings_button.config(state=tk.DISABLED)
            self._last_fw_check = None

        def apply_settings():
            if changed:
                self.monitor.set_target(s.device_host)
            if changed or (s.thresholds, s.reenable_at) != (previous.thresholds, previous.reenable_at):
                with self._notifier_lock:
                    new = ThresholdNotifier(tuple(s.thresholds), s.reenable_at)
                    if not self.ws.connected:
                        new.pause()
                    self.monitor.notifier = self.notifier = new

        self.save_btn.config(state=tk.DISABLED)
        with self._snap_lock:
            self._target_pending = changed
        self._commands.put(apply_settings)
        if self.local_http is not None:
            if s.local_http_enabled:
                self.local_http.start()
            else:
                self.local_http.stop()
            self.local_http_label.config(text=self._local_http_status_text(lang))
        self.status_line.config(text=t(lang, "settings_saved" if registered else "startup_error"))

    def _hide_to_tray(self) -> None:
        """閉じるボタンはトレイへ格納する（終了しない。②）。"""
        if self._tray is not None and not self._tray_ready.is_set():
            self.root.after(100, self._hide_to_tray)
        elif self._tray is not None and self._tray.visible:
            self.root.withdraw()
        else:
            self.root.quit()

    def run(self) -> None:
        try:
            tray = self._make_tray()
        except (OSError, RuntimeError):
            tray = None
        try:
            self.root.mainloop()
        finally:
            self._stop.set()
            if self.local_http is not None:
                self.local_http.stop()
            if tray is not None:
                tray.stop()

    def _tray_image(self, soc: int | None):
        img = Image.new("RGB", (64, 64), (40, 40, 40))
        d = ImageDraw.Draw(img)
        if soc is not None:
            # バーは描画枠 y=8..56（48px幅）に収める（soc=100でも上端からはみ出さない）
            y0 = max(8, 56 - int(soc * 0.48))
            d.rectangle((8, y0, 56, 56), fill=(220, 220, 60))
        return img

    def _make_tray(self):
        if not _TRAY_AVAILABLE:
            return None

        def open_icon(icon):
            # pystrayスレッドからTkを直接触らない。メインスレッドが復元する（②）
            self._want_show.set()

        def quit_icon(icon):
            # root.after を別スレッドから呼ぶのはスレッド安全性違反。イベント経由で終了
            self._want_quit.set()

        menu = pystray.Menu(
            pystray.MenuItem(t(self.settings.language, "app_title"), open_icon, default=True),
            pystray.MenuItem(t(self.settings.language, "tray_quit"), quit_icon),
        )
        # Icon に渡すのは PIL.Image インスタンス（関数そのものを渡すと起動失敗。②）
        tray = pystray.Icon(
            "ftbattery", self._tray_image(None), t(self.settings.language, "app_title"), menu
        )
        def setup(icon):
            try:
                icon.visible = True
            finally:
                self._tray_ready.set()

        tray.run_detached(setup=setup)
        self._tray = tray
        return tray
