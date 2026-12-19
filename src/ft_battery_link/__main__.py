"""アプリ本体の起動。

多重起動防止 -> 設定読み込み -> 閾値状態機械 -> サンプリングエンジン
-> GUI（on_status 登録）-> XSOverlay接続開始。
接続開始は App 生成後（on_status 登録後）に行い、初回接続状態の取りこぼしを防ぐ。
"""
from __future__ import annotations

import sys
from pathlib import Path

from .auto_start import MINIMIZED_FLAG, registered_here, registered_minimized
from .config import Settings, load_settings
from .discovery import default_settings_path, detect_host
from .engine import BatteryMonitor
from .gui import App
from .local_http import LocalBatteryServer
from .migration import migrate_legacy
from .notify import SettingsNameNotifier, ThresholdNotifier
from .openvr_bridge import OpenVRBatteryBridge
from .single_instance import acquire, release, signal_existing
from .state import load_verified_ip, save_verified_ip
from .xsoverlay import XSOverlayClient


def main() -> int:
    if not acquire():
        signal_existing()
        print("既に起動しています（多重起動防止）")
        return 0

    try:
        return _run()
    finally:
        release()


def _run() -> int:
    preview = "--preview" in sys.argv[1:]
    start_minimized = (not preview) and (MINIMIZED_FLAG in sys.argv[1:])
    if not preview and not migrate_legacy():
        from tkinter import messagebox

        if not messagebox.askyesno(
            "FT Battery Link",
            "旧版のデータを一部移行できませんでした。次回起動時に再試行します。"
            "このまま続けますか？ 新しく保存したデータが優先されます。\n\n"
            "Some previous data could not be imported. We will retry on next launch. "
            "Continue now? Newly saved data takes priority.",
        ):
            return 0
    settings = Settings(use_baballonia_detection=False) if preview else load_settings()
    if not preview and getattr(sys, "frozen", False):
        settings.auto_start = registered_here()
        if settings.auto_start:
            settings.auto_start_minimized = registered_minimized()
    notifier = ThresholdNotifier(tuple(settings.thresholds), settings.reenable_at)
    notifier.pause()  # XSOverlay 接続確認までは休止
    settings_notifier = SettingsNameNotifier()

    ws = XSOverlayClient(settings.xsoverlay_ws_url)
    local_http = LocalBatteryServer()
    openvr_bridge = (
        None
        if preview
        else OpenVRBatteryBridge(
            ttl_seconds=settings.expire_seconds,
            enabled=settings.openvr_driver_enabled,
        )
    )
    if openvr_bridge is not None and not settings.openvr_driver_enabled:
        openvr_bridge.mark_stopped()
    detect_fn = None
    if settings.use_baballonia_detection:
        path = Path(settings.baballonia_settings_path) if settings.baballonia_settings_path else default_settings_path()
        detect_fn = lambda: detect_host(path)

    monitor = BatteryMonitor(
        host=settings.device_host,
        port=settings.device_port,
        detect_fn=detect_fn,
        fetch_interval=settings.fetch_interval_seconds,
        expire_seconds=settings.expire_seconds,
        notifier=notifier,
        settings_notifier=settings_notifier,
        save_verified=None if preview else save_verified_ip,
        load_verified=None if preview else load_verified_ip,
    )
    app = App(
        settings,
        monitor,
        ws,
        local_http=local_http,
        openvr_bridge=openvr_bridge,
        start_minimized=start_minimized,
    )  # on_status は App.__init__ で登録される
    if preview:
        # 表示確認中は通信・設定保存・自動起動の変更を行わない
        for widget in (
            app.save_btn,
            app.auto_start_cb,
            app.auto_start_minimized_cb,
            app.openvr_cb,
            app.local_http_cb,
            app.conn_btn,
            app.notify_btn,
        ):
            widget.config(state="disabled")
        app.root.protocol("WM_DELETE_WINDOW", app.root.quit)
        app.status_line.config(text="プレビュー（通信・保存なし） / Offline preview")
    else:
        ws.start()  # 登録後に接続開始
        if settings.local_http_enabled:
            local_http.start()
    try:
        app.run()
    finally:
        if openvr_bridge is not None:
            openvr_bridge.mark_stopped(permanent=True)
        local_http.stop()
        ws.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
