"""tkinter GUI（日英）とトレイ常駐（pystray があれば optional）。

表示更新は display_interval（既定15秒）、取得は fetch_interval（既定30秒）、
失効は expire_seconds（既定75秒）。通知は XSOverlay 接続時のみ送信し、
停止中は閾値状態機械を休止する。
"""
from __future__ import annotations

import threading
import time
import webbrowser
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import ttk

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
from .notify import ThresholdNotifier
from .xsoverlay import XSOverlayClient

REGISTRY_DEFAULT = Path(__file__).parent / "data" / "fw_registry.json"

try:  # トレイは optional（失敗してもアプリ本体は動く）
    import pystray
    from PIL import Image, ImageDraw
    _TRAY_AVAILABLE = True
except ImportError:
    _TRAY_AVAILABLE = False


class App:
    def __init__(self, settings: Settings, monitor: BatteryMonitor, ws: XSOverlayClient) -> None:
        self.settings = settings
        self.monitor = monitor
        self.ws = ws
        self.notifier: ThresholdNotifier = monitor.notifier  # type: ignore[assignment]

        self._snap_lock = threading.Lock()
        self._snapshot: BatterySnapshot | None = None
        self._stop = threading.Event()
        self._last_display = 0.0
        self._last_fw_check: datetime | None = None

        self.root = tk.Tk()
        self.root.title(t(settings.language, "app_title"))
        self._build()

        ws.on_status = self._on_ws_status
        threading.Thread(target=self._poller, daemon=True).start()
        self._ui_tick()

    # --- UI 構築 ---
    def _build(self) -> None:
        lang = self.settings.language
        pad = {"padx": 8, "pady": 4}

        self.progress = ttk.Progressbar(self.root, maximum=100, length=260)
        self.progress.grid(row=0, column=0, columnspan=3, sticky="we", **pad)
        self.battery_label = tk.Label(self.root, text=t(lang, "battery"))
        self.battery_label.grid(row=1, column=0, columnspan=3, **pad)

        self.conn_label = tk.Label(self.root, text=t(lang, "state_unset"))
        self.conn_label.grid(row=2, column=0, **pad)
        self.ws_label = tk.Label(self.root, text=t(lang, "xsoverlay_stopped"))
        self.ws_label.grid(row=2, column=1, **pad)
        wrist = (
            t(lang, "wrist_on") if self.settings.wrist_battery_display else t(lang, "wrist_hold")
        )
        tk.Label(self.root, text=wrist).grid(row=2, column=2, **pad)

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

        tk.Button(self.root, text=t(lang, "button_conn_test"), command=self.test_connection).grid(
            row=6, column=0, **pad
        )
        tk.Button(self.root, text=t(lang, "button_notify_test"), command=self.test_notification).grid(
            row=6, column=1, **pad
        )
        tk.Button(self.root, text=t(lang, "button_fw_check"), command=self.fw_check).grid(
            row=6, column=2, **pad
        )

        self.threshold_var = tk.StringVar(value=", ".join(str(x) for x in self.settings.thresholds))
        tk.Label(self.root, text=t(lang, "thresholds")).grid(row=7, column=0, **pad)
        tk.Entry(self.root, textvariable=self.threshold_var, width=12).grid(row=7, column=1, **pad)

        self.auto_start_var = tk.BooleanVar(value=self.settings.auto_start)
        tk.Checkbutton(self.root, text=t(lang, "auto_start"), variable=self.auto_start_var).grid(
            row=8, column=0, **pad
        )
        self.fw_auto_var = tk.BooleanVar(value=self.settings.fw_auto_check)
        tk.Checkbutton(self.root, text=t(lang, "fw_auto_check"), variable=self.fw_auto_var).grid(
            row=8, column=1, **pad
        )
        tk.Button(self.root, text=t(lang, "settings_saved"), command=self.save).grid(
            row=8, column=2, **pad
        )

        self.status_line = tk.Label(self.root, text="")
        self.status_line.grid(row=9, column=0, columnspan=3, **pad)

    # --- 背景スレッド ---
    def _poller(self) -> None:
        while not self._stop.is_set():
            snap = self.monitor.tick()
            with self._snap_lock:
                self._snapshot = snap
            if snap.notification_level is not None:
                lang = self.settings.language
                self.ws.send_notification(t(lang, "notify_battery_low", level=snap.notification_level))
            if snap.settings_alert:  # FW更新+設定名空/変更は1回だけ復旧案内（⑤）
                self.ws.send_notification(t(self.settings.language, "notify_settings_name_changed"))
            time.sleep(1)

    def _on_ws_status(self, running: bool) -> None:
        if self.notifier is not None:
            if running:
                self.notifier.resume()
            else:
                self.notifier.pause()  # 停止時休止、復帰時再開

    def _ui_tick(self) -> None:
        lang = self.settings.language
        with self._snap_lock:
            snap = self._snapshot
        now = time.monotonic()
        if snap is not None and now - self._last_display >= self.settings.display_interval_seconds:
            self._last_display = now
            if snap.state == STATE_OK and snap.soc is not None:
                self.progress["value"] = snap.soc
                self.battery_label.config(
                    text=f"{t(lang, 'battery')}: {snap.soc}%"
                    + (f" (FW {snap.version})" if snap.version else "")
                )
            elif snap.state == STATE_EXPIRED:
                self.progress["value"] = 0
                self.battery_label.config(text=f"{t(lang, 'battery')}: -")
            state_text = {
                STATE_OK: t(lang, "state_ok"),
                STATE_FAILED: t(lang, "state_failed"),
                STATE_EXPIRED: t(lang, "state_expired"),
                STATE_UNSET: t(lang, "state_unset"),
            }[snap.state]
            self.conn_label.config(text=state_text)
            if snap.last_success is not None:
                self.updated_label.config(
                    text=t(lang, "last_update") + ": "
                    + datetime.now().strftime("%H:%M:%S")
                )
            # MDNS設定名・名前解決・IP一致を別々に更新（失敗は消失と断定しない）
            if snap.mdns_name is None:
                self.mdns_name_label.config(text=t(lang, "mdns_name") + ": " + t(lang, "mdns_name_missing"))
            elif snap.mdns_name == "":
                self.mdns_name_label.config(text=t(lang, "mdns_name") + ": " + t(lang, "mdns_name_empty"))
            else:
                self.mdns_name_label.config(text=t(lang, "mdns_name") + ": " + snap.mdns_name)
            if snap.mdns_name is None:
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
        self.ws_label.config(
            text=t(lang, "xsoverlay_running" if self.ws.connected else "xsoverlay_stopped")
        )
        # 任意の24時間ごとFW確認（既定OFF）
        if self.settings.fw_auto_check:
            now_dt = datetime.now()
            if (
                self._last_fw_check is None
                or (now_dt - self._last_fw_check).total_seconds()
                >= self.settings.fw_check_interval_hours * 3600
            ):
                self._last_fw_check = now_dt
                self.fw_check()
        self.root.after(1000, self._ui_tick)

    # --- アクション ---
    def test_connection(self) -> None:
        snap = self.monitor.tick()
        lang = self.settings.language
        self.status_line.config(
            text=f"{t(lang, 'state_ok') if snap.state == STATE_OK else t(lang, 'state_failed')}"
            + (f" ({snap.error})" if snap.error else "")
        )

    def test_notification(self) -> None:
        lang = self.settings.language
        ok = self.ws.send_notification(t(lang, "button_notify_test"))
        self.status_line.config(
            text=t(lang, "xsoverlay_running" if ok else "xsoverlay_stopped")
        )

    def open_settings(self) -> None:
        """検証済みIPの本体設定画面（機器ルートページ）を開く。/ota は使わない。"""
        lang = self.settings.language
        with self._snap_lock:
            snap = self._snapshot
        ip = snap.verified_ip if snap else None
        if not ip:
            self.status_line.config(text=t(lang, "settings_no_verified"))
            return
        url = f"http://{ip}:{self.settings.device_port}/"
        if not webbrowser.open(url):
            self.status_line.config(text=t(lang, "settings_no_verified"))

    def fw_check(self) -> None:
        lang = self.settings.language
        with self._snap_lock:
            snap = self._snapshot
        current = snap.version if snap else None
        result = check_firmware(current, Path(self.settings.fw_registry_path or REGISTRY_DEFAULT))
        self.fw_current.config(text=t(lang, "fw_current") + ": " + (current or "-"))
        if result.state == STATE_VERIFIED:
            self.fw_latest.config(text=t(lang, "fw_latest") + ": " + (result.latest or "-"))
            self.fw_verified.config(text=t(lang, "fw_verified_at") + ": " + (result.verified_at or "-"))
            if result.newer:
                self.ws.send_notification(t(lang, "notify_fw_new", version=result.latest or "?"))
        else:
            reason = result.reason or t(lang, "fw_none_registered")
            self.fw_latest.config(text=t(lang, "fw_cannot_verify") + f" ({reason})")
            self.fw_verified.config(text=t(lang, "fw_verified_at") + ": -")

    def save(self) -> None:
        lang = self.settings.language
        try:
            thresholds = [int(x.strip()) for x in self.threshold_var.value.split(",") if x.strip()]
        except ValueError:
            thresholds = self.settings.thresholds
        # GUIで変更していない設定項目（周期・検出・WS URL等）を保持する
        s = Settings(**{
            **asdict(self.settings),
            "language": lang,
            "thresholds": thresholds,
            "auto_start": self.auto_start_var.get(),
            "fw_auto_check": self.fw_auto_var.get(),
        })
        self.settings = s
        path = save_settings(s)
        from .auto_start import disable, enable

        if s.auto_start:
            enable()
        else:
            disable()
        self.monitor.notifier = ThresholdNotifier(tuple(s.thresholds), s.reenable_at)  # 閾値変更反映
        self.status_line.config(text=t(lang, "settings_saved") + f": {path.name}")

    def run(self) -> None:
        tray = self._make_tray()
        try:
            self.root.mainloop()
        finally:
            self._stop.set()
            if tray is not None:
                tray.stop()

    def _make_tray(self):
        if not _TRAY_AVAILABLE:
            return None
        def image():
            img = Image.new("RGB", (64, 64), (40, 40, 40))
            d = ImageDraw.Draw(img)
            with self._snap_lock:
                soc = self._snapshot.soc if self._snapshot else None
            if soc is not None:
                d.rectangle((8, 56 - int(soc * 0.75), 56, 56), fill=(220, 220, 60))
            return img

        def open_icon(icon):
            icon.visible = True

        def quit_icon(icon):
            icon.stop()
            self.root.after(0, self.root.quit)

        menu = pystray.Menu(
            # MenuItem に title 属性は無い。表示文字は固定文字列（アプリ名）を使う
            pystray.MenuItem(t(self.settings.language, "app_title"), open_icon),
            pystray.MenuItem("Quit", quit_icon),
        )
        tray = pystray.Icon("ftbattery", image, t(self.settings.language, "app_title"), menu)
        tray.run_detached()
        return tray
