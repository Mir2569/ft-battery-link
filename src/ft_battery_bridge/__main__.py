"""アプリ本体の起動。

多重起動防止 -> 設定読み込み -> 閾値状態機械 -> XSOverlay接続開始
-> サンプリングエンジン -> GUI。
"""
from __future__ import annotations

import sys
from pathlib import Path

from .config import load_settings
from .discovery import default_settings_path, detect_host
from .engine import BatteryMonitor
from .gui import App
from .notify import SettingsNameNotifier, ThresholdNotifier
from .single_instance import acquire, release
from .state import load_verified_ip, save_verified_ip
from .xsoverlay import XSOverlayClient


def main() -> int:
    if not acquire():
        print("既に起動しています（多重起動防止）")
        return 0

    settings = load_settings()
    notifier = ThresholdNotifier(tuple(settings.thresholds), settings.reenable_at)
    notifier.pause()  # XSOverlay 接続確認までは休止
    settings_notifier = SettingsNameNotifier()

    ws = XSOverlayClient(settings.xsoverlay_ws_url)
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
        save_verified=save_verified_ip,
        load_verified=load_verified_ip,
    )
    ws.start()

    app = App(settings, monitor, ws)
    try:
        app.run()
    finally:
        ws.stop()
        release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
