"""tkinter GUI（日英・ダーク/ライト/システム連動テーマ対応）とトレイ常駐（pystray があれば optional）。

表示更新は display_interval（既定15秒）、取得は fetch_interval（既定30秒）、
失効は expire_seconds（既定75秒）。通知は XSOverlay 接続時のみ送信し、
停止中は閾値状態機械を休止する。
ワーカースレッド・pystrayスレッドの結果は Tk を直接触らず queue/Event 経由で
メインスレッド（_ui_tick）が適用する（スレッド安全性）。
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import queue
import sys
import threading
import time
import webbrowser
from dataclasses import asdict, dataclass, replace
from typing import Callable, Literal, Sequence

import tkinter as tk
from tkinter import font as tkfont

from .config import Settings, VALID_THEMES, save_settings
from .discovery import parse_host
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
from .i18n import t
from .icons import asset_path, render_tray_icon
from .notify import ThresholdNotifier
from .openvr_bridge import OpenVRBatteryBridge, is_driver_registered
from .single_instance import close_activate_signal, listen_activate_signal, poll_activate_signal
from .state import is_lan_ip_literal
from .xsoverlay import XSOverlayClient

DISCORD_URL = "https://discord.gg/yKf9C8JRHh"
FW_GUIDE_URL = "https://angry-omelet-2c9.notion.site/3fb0cdbfcda680a7bbe3ecabc8a1f2ea"
_UI_TICK_INTERVAL_MS = 200
_LOCK_TYPES = (type(threading.Lock()), type(threading.RLock()))
_POLL_TIMEOUT = object()


@dataclass(frozen=True)
class _PollerCommand:
    """ポーラーへ渡す型付きコマンド。既存テスト互換のため callable としても呼べる。"""

    kind: Literal["apply_settings", "test", "stop"]
    callback: Callable[[], None] | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("apply_settings", "test", "stop"):
            raise ValueError(f"unknown poller command kind: {self.kind!r}")
        if self.kind == "apply_settings" and not callable(self.callback):
            raise ValueError("apply_settings command requires a callable callback")

    def __call__(self) -> None:
        if self.callback is not None:
            self.callback()

try:  # Pillow はヘッダーやトレイアイコン描画に利用
    from PIL import Image, ImageDraw, ImageTk
    _PIL_AVAILABLE = True
except ImportError:
    _PIL_AVAILABLE = False

try:  # トレイは optional（失敗してもアプリ本体は動く）
    import pystray
    _TRAY_AVAILABLE = _PIL_AVAILABLE
except ImportError:
    _TRAY_AVAILABLE = False

FONT_FAMILY = "Yu Gothic UI" if sys.platform == "win32" else "TkDefaultFont"
FONT_MONO = "Consolas" if sys.platform == "win32" else "TkFixedFont"

COLOR_OK = "#22C55E"
COLOR_OK_RETAINED = "#16A34A"
COLOR_WARN = "#F59E0B"
COLOR_WARN_RETAINED = "#D97706"
COLOR_ERR = "#EF4444"
COLOR_ERR_RETAINED = "#DC2626"

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "window": "#0F172A",
        "card": "#1E293B",
        "card_inner": "#162032",
        "input": "#0B1220",
        "border": "#334155",
        "gauge_bg": "#0B1220",
        "gauge_border": "#475569",
        "gauge_cap": "#64748B",
        "gauge_tick": "#1E293B",
        "fg_primary": "#F8FAFC",
        "fg_secondary": "#CBD5E1",
        "fg_muted": "#94A3B8",
        "fg_disabled": "#64748B",
        "accent_primary": "#2563EB",
        "accent_primary_hover": "#3B82F6",
        "accent_cyan": "#38BDF8",
        "btn_secondary": "#334155",
        "btn_secondary_hover": "#475569",
        "btn_secondary_fg": "#F8FAFC",
        "tab_active_bg": "#1E293B",
        "tab_active_fg": "#F8FAFC",
        "tab_active_accent": "#38BDF8",
        "tab_inactive_bg": "#162032",
        "tab_inactive_fg": "#94A3B8",
        "tab_inactive_hover": "#253349",
        "bg_ok": "#064E3B",
        "fg_ok": "#6EE7B7",
        "bg_warn": "#451A03",
        "fg_warn": "#FCD34D",
        "bg_err": "#450A0A",
        "fg_err": "#FCA5A5",
        "bg_neutral": "#263348",
        "fg_neutral": "#CBD5E1",
        "status_ok": "#6EE7B7",
        "status_warn": "#FCD34D",
        "status_err": "#FCA5A5",
        "ok_hi": "#86EFAC",
        "warn_hi": "#FDE68A",
        "err_hi": "#FCA5A5",
        "ok_text": "#22C55E",
        "warn_text": "#F59E0B",
        "err_text": "#EF4444",
    },
    "light": {
        "window": "#F1F5F9",
        "card": "#FFFFFF",
        "card_inner": "#F8FAFC",
        "input": "#FFFFFF",
        "border": "#CBD5E1",
        "gauge_bg": "#E2E8F0",
        "gauge_border": "#94A3B8",
        "gauge_cap": "#64748B",
        "gauge_tick": "#CBD5E1",
        "fg_primary": "#0F172A",
        "fg_secondary": "#334155",
        "fg_muted": "#64748B",
        "fg_disabled": "#94A3B8",
        "accent_primary": "#2563EB",
        "accent_primary_hover": "#1D4ED8",
        "accent_cyan": "#0284C7",
        "btn_secondary": "#E2E8F0",
        "btn_secondary_hover": "#CBD5E1",
        "btn_secondary_fg": "#0F172A",
        "tab_active_bg": "#FFFFFF",
        "tab_active_fg": "#0F172A",
        "tab_active_accent": "#2563EB",
        "tab_inactive_bg": "#E2E8F0",
        "tab_inactive_fg": "#475569",
        "tab_inactive_hover": "#CBD5E1",
        "bg_ok": "#DCFCE7",
        "fg_ok": "#166534",
        "bg_warn": "#FEF3C7",
        "fg_warn": "#92400E",
        "bg_err": "#FEE2E2",
        "fg_err": "#991B1B",
        "bg_neutral": "#E2E8F0",
        "fg_neutral": "#334155",
        "status_ok": "#15803D",
        "status_warn": "#B45309",
        "status_err": "#B91C1C",
        "ok_hi": "#86EFAC",
        "warn_hi": "#FDE68A",
        "err_hi": "#FCA5A5",
        "ok_text": "#16A34A",
        "warn_text": "#D97706",
        "err_text": "#DC2626",
    },
}


def detect_system_theme() -> str:
    """Windows の個人用設定（AppsUseLightTheme）からシステムテーマを判定する。"""
    if sys.platform != "win32":
        return "dark"
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return "light" if int(value) == 1 else "dark"
    except (OSError, ValueError, TypeError):
        return "dark"


def resolve_theme(mode: str) -> str:
    """設定値（system / dark / light）を実際の描画テーマ（dark / light）へ解決する。"""
    if mode in ("dark", "light"):
        return mode
    return detect_system_theme()


def _work_area_size(root: tk.Misc) -> tuple[int, int]:
    """タスクバーを除いた作業領域の幅・高さを返す。"""
    if sys.platform == "win32":
        try:
            rect = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                w = int(rect.right - rect.left)
                h = int(rect.bottom - rect.top)
                if w > 0 and h > 0:
                    return w, h
        except (AttributeError, OSError):
            pass
    try:
        sw = max(360, int(root.winfo_screenwidth()))
        sh = max(400, int(root.winfo_screenheight()) - 64)
        return sw, sh
    except tk.TclError:
        return 1280, 720


def _configure_windows_platform() -> None:
    """Windows タスクバーアイコン分離用の AppUserModelID と DPI 認識を設定する。"""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FTBatteryLink.App")
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def _apply_windows_titlebar_theme(root: tk.Misc, resolved: str) -> None:
    """Windows 10/11 のウィンドウタイトルバーをダーク／ライトに同期する。"""
    if sys.platform != "win32":
        return
    try:
        root.update_idletasks()
        user32 = ctypes.WinDLL("user32")
        user32.GetParent.argtypes = [wintypes.HWND]
        user32.GetParent.restype = wintypes.HWND
        dwmapi = ctypes.WinDLL("dwmapi")
        dwmapi.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        wid = root.winfo_id()
        hwnd = user32.GetParent(wid) or wid
        dark = ctypes.c_int(1 if resolved == "dark" else 0)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE
            if dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(dark), ctypes.sizeof(dark)
            ) == 0:
                break
    except (AttributeError, OSError, tk.TclError, ctypes.ArgumentError):
        pass


def _soc_gauge_colors(
    soc: int | None, state: str, palette: dict[str, str] | None = None
) -> tuple[str, str, str]:
    """残量と通信状態に応じた（バー本体色, ハイライト色, 数値文字色）を返す。"""
    p = palette or PALETTES["dark"]
    if soc is None:
        return p["fg_disabled"], p["fg_muted"], p["fg_muted"]
    retained = state == STATE_FAILED
    if soc <= 20:
        return (COLOR_ERR_RETAINED if retained else COLOR_ERR), p["err_hi"], p["err_text"]
    if soc <= 49:
        return (COLOR_WARN_RETAINED if retained else COLOR_WARN), p["warn_hi"], p["warn_text"]
    return (COLOR_OK_RETAINED if retained else COLOR_OK), p["ok_hi"], p["ok_text"]


def _alerts_summary_text(lang: str, thresholds: Sequence[int]) -> str:
    """設定済み閾値一覧のゲージ下凡例文字列を返す。"""
    ordered = sorted({int(x) for x in thresholds if 0 <= int(x) < 100}, reverse=True)
    levels = " / ".join(str(x) for x in ordered) + "%" if ordered else "-"
    return "▲ " + t(lang, "gauge_alerts", levels=levels)


class BatteryGauge(tk.Canvas):
    """カスタム描画のバッテリー残量ゲージ。

    `progress["value"]` の読み書き互換を保ちつつ、DPI倍率に応じた高さと間隔で
    色分けバー・目盛り・三角閾値マーカー（文字行と分離）を描画する。
    """

    def __init__(self, master: tk.Misc, height: int | None = None, **kwargs) -> None:
        self._palette: dict[str, str] = PALETTES["dark"]
        kwargs.setdefault("bg", self._palette["card"])
        kwargs.setdefault("highlightthickness", 0)
        kwargs.setdefault("bd", 0)
        super().__init__(master, **kwargs)
        self._scale_font = tkfont.Font(family=FONT_FAMILY, size=7)
        metrics = self._layout_metrics()
        self.configure(height=height if height is not None else metrics["total_h"])
        self._value: int = 0
        self._soc: int | None = None
        self._state: str = STATE_UNSET
        self._thresholds: tuple[int, ...] = ()
        self.bind("<Configure>", lambda _e: self._redraw())

    def _layout_metrics(self) -> dict[str, int]:
        """フォント実測 linespace から本体・三角行・文字行の高さと間隔を算出する。"""
        ls = max(10, int(self._scale_font.metrics("linespace")))
        body_y0 = 3
        body_h = max(20, int(round(ls * 1.55)))
        body_y1 = body_y0 + body_h
        tri_gap = max(2, int(round(ls * 0.18)))
        tri_h = max(5, int(round(ls * 0.42)))
        tri_half_w = max(3, int(round(tri_h * 0.65)))
        tri_top = body_y1 + tri_gap
        tri_bottom = tri_top + tri_h
        label_gap = max(2, int(round(ls * 0.18)))
        label_top = tri_bottom + label_gap
        bottom_pad = max(2, int(round(ls * 0.15)))
        total_h = label_top + ls + bottom_pad
        return {
            "ls": ls,
            "body_y0": body_y0,
            "body_y1": body_y1,
            "tri_top": tri_top,
            "tri_bottom": tri_bottom,
            "tri_half_w": tri_half_w,
            "label_top": label_top,
            "total_h": total_h,
        }

    def set_palette(self, palette: dict[str, str]) -> None:
        """テーマパレットを更新してゲージを再描画する。"""
        self._palette = palette
        self.configure(bg=palette["card"])
        self._redraw()

    def __getitem__(self, key: str):
        if key == "value":
            return self._value
        return super().__getitem__(key)

    def __setitem__(self, key: str, value) -> None:
        if key == "value":
            clamped = max(0, min(100, int(value))) if value is not None else 0
            self._value = clamped
            if value is None:
                self._soc = None
            elif self._soc is None and clamped > 0:
                self._soc = clamped
            self._redraw()
            return
        super().__setitem__(key, value)

    def set_reading(
        self,
        soc: int | None,
        state: str = STATE_OK,
        thresholds: Sequence[int] | None = None,
    ) -> None:
        """残量・接続状態・通知閾値をまとめて反映し再描画する。"""
        self._soc = None if soc is None else max(0, min(100, int(soc)))
        self._value = 0 if self._soc is None else self._soc
        self._state = state
        if thresholds is not None:
            self._thresholds = tuple(sorted({int(x) for x in thresholds if 0 <= int(x) < 100}))
        self._redraw()

    def _draw_rounded_box(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        r: float,
        fill: str,
        outline: str = "",
        width: float = 1.0,
    ) -> None:
        r = max(0.0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
        if r <= 0.5:
            self.create_rectangle(x0, y0, x1, y1, fill=fill, outline=outline, width=width)
            return
        d = r * 2.0
        self.create_rectangle(x0 + r, y0, x1 - r, y1, fill=fill, outline="")
        self.create_rectangle(x0, y0 + r, x1, y1 - r, fill=fill, outline="")
        self.create_oval(x0, y0, x0 + d, y0 + d, fill=fill, outline="")
        self.create_oval(x1 - d, y0, x1, y0 + d, fill=fill, outline="")
        self.create_oval(x0, y1 - d, x0 + d, y1, fill=fill, outline="")
        self.create_oval(x1 - d, y1 - d, x1, y1, fill=fill, outline="")
        if outline:
            self.create_arc(x0, y0, x0 + d, y0 + d, start=90, extent=90, style=tk.ARC, outline=outline, width=width)
            self.create_arc(x1 - d, y0, x1, y0 + d, start=0, extent=90, style=tk.ARC, outline=outline, width=width)
            self.create_arc(x0, y1 - d, x0 + d, y1, start=180, extent=90, style=tk.ARC, outline=outline, width=width)
            self.create_arc(x1 - d, y1 - d, x1, y1, start=270, extent=90, style=tk.ARC, outline=outline, width=width)
            self.create_line(x0 + r, y0, x1 - r, y0, fill=outline, width=width)
            self.create_line(x0 + r, y1, x1 - r, y1, fill=outline, width=width)
            self.create_line(x0, y0 + r, x0, y1 - r, fill=outline, width=width)
            self.create_line(x1, y0 + r, x1, y1 - r, fill=outline, width=width)

    def _redraw(self) -> None:
        self.delete("all")
        p = self._palette
        m = self._layout_metrics()
        if int(float(self.cget("height") or 0)) != m["total_h"]:
            self.configure(height=m["total_h"])

        w = self.winfo_width()
        if w <= 4:
            w = int(float(self.cget("width") or 280))

        cap_w = max(5, int(round(m["ls"] * 0.45)))
        cap_gap = 2
        body_x0 = 2
        body_y0 = m["body_y0"]
        body_x1 = max(body_x0 + 40, w - cap_w - cap_gap - 2)
        body_y1 = m["body_y1"]
        body_h = body_y1 - body_y0

        # 筐体本体と右端バッテリー端子キャップ
        self._draw_rounded_box(
            body_x0, body_y0, body_x1, body_y1, r=6,
            fill=p["gauge_bg"], outline=p["gauge_border"], width=1.5,
        )
        cap_h = max(8, int(body_h * 0.44))
        cap_y0 = body_y0 + (body_h - cap_h) // 2
        self._draw_rounded_box(
            body_x1 + cap_gap, cap_y0, body_x1 + cap_gap + cap_w, cap_y0 + cap_h,
            r=2, fill=p["gauge_cap"], outline="",
        )

        # 残量バー（内側パディング内に描画）
        inner_pad = 3
        in_x0 = body_x0 + inner_pad
        in_y0 = body_y0 + inner_pad
        in_x1 = body_x1 - inner_pad
        in_y1 = body_y1 - inner_pad
        in_w = max(1, in_x1 - in_x0)
        in_h = max(4, in_y1 - in_y0)

        fill_color, hi_color, _ = _soc_gauge_colors(self._soc, self._state, p)
        if self._soc is not None and self._soc > 0:
            bar_w = max(6, int(round(in_w * (self._soc / 100.0))))
            bar_x1 = min(in_x1, in_x0 + bar_w)
            self._draw_rounded_box(in_x0, in_y0, bar_x1, in_y1, r=4, fill=fill_color, outline="")
            if in_h >= 10 and bar_w >= 8:
                hi_h = max(2, int(in_h * 0.22))
                self._draw_rounded_box(
                    in_x0 + 1, in_y0 + 1, bar_x1 - 1, in_y0 + 1 + hi_h,
                    r=2, fill=hi_color, outline="",
                )

        # 25% / 50% / 75% の目盛り線
        for pct in (25, 50, 75):
            tx = in_x0 + in_w * (pct / 100.0)
            self.create_line(tx, in_y0 + 1, tx, in_y1 - 1, fill=p["gauge_tick"], width=1)

        # 閾値三角マーカー専用行（文字行と完全分離し、三角表示に統一）
        tri_top = m["tri_top"]
        tri_bottom = m["tri_bottom"]
        half_w = m["tri_half_w"]
        for th in self._thresholds:
            mx = in_x0 + in_w * (th / 100.0)
            self.create_polygon(
                mx, tri_top,
                mx - half_w, tri_bottom,
                mx + half_w, tri_bottom,
                fill=COLOR_WARN,
                outline="",
                tags=("threshold_marker",),
            )

        # スケール文字専用行（measure で衝突回避）
        label_top = m["label_top"]
        w0 = self._scale_font.measure("0%")
        w50 = self._scale_font.measure("50%")
        w100 = self._scale_font.measure("100%")
        self.create_text(
            in_x0, label_top, text="0%", fill=p["fg_muted"],
            font=self._scale_font, anchor="nw", tags=("scale_label",),
        )
        mid_x = in_x0 + in_w * 0.5
        gap_min = max(6, int(round(m["ls"] * 0.4)))
        if (in_x0 + w0 + gap_min <= mid_x - w50 / 2.0) and (mid_x + w50 / 2.0 + gap_min <= in_x1 - w100):
            self.create_text(
                mid_x, label_top, text="50%", fill=p["fg_muted"],
                font=self._scale_font, anchor="n", tags=("scale_label",),
            )
        if in_x0 + w0 + gap_min <= in_x1 - w100:
            self.create_text(
                in_x1, label_top, text="100%", fill=p["fg_muted"],
                font=self._scale_font, anchor="ne", tags=("scale_label",),
            )


class App:
    _requested_generation = 0
    _applied_generation = 0

    def __init__(
        self,
        settings: Settings,
        monitor: BatteryMonitor,
        ws: XSOverlayClient,
        *,
        openvr_bridge: OpenVRBatteryBridge | None = None,
        start_minimized: bool = False,
    ) -> None:
        self.settings = settings
        self.monitor = monitor
        self.ws = ws
        self.openvr_bridge = openvr_bridge
        self.notifier: ThresholdNotifier = monitor.notifier  # type: ignore[assignment]

        self._snap_lock = threading.Lock()
        monitor_notifier_lock = getattr(monitor, "notifier_lock", None)
        self._notifier_lock = (
            monitor_notifier_lock
            if isinstance(monitor_notifier_lock, _LOCK_TYPES)
            else threading.RLock()
        )
        self._requested_generation = 0
        self._applied_generation = 0
        self._shutdown_done = False
        self._snapshot: BatterySnapshot | None = None
        self._commands = queue.Queue()
        self._tray_ready = threading.Event()
        self._target_pending = False
        self._stop = threading.Event()
        self._last_display = float("-inf")

        # ワーカー/pystrayスレッド結果のマーシャリング（メインスレッドのみTkを触る）
        self._ui_events: queue.Queue = queue.Queue()
        self._want_show = threading.Event()
        self._want_quit = threading.Event()
        self._tray = None
        self._tray_soc: int | None = None
        self._window_icon_photo = None
        self._window_icon_applied = False
        self._header_icon_photo = None
        self._styled_ui = False
        self._resolved_theme = resolve_theme(settings.theme)
        self._palette = PALETTES[self._resolved_theme]
        self._active_tab = 0
        self._conn_tone = "neutral"
        self._ws_tone = "ok" if ws.connected else "warn"
        self._status_tone = "neutral"
        self._status_key: str | None = None
        self._last_theme_check: float = 0.0
        self._last_wrap_w: int = 0
        self._last_footer_wrap_w: int = 0
        self._can_scroll = False
        self._ui_tick_id: str | None = None
        self._scroll_idle_id: str | None = None
        self._start_minimized = bool(start_minimized)

        _configure_windows_platform()
        self.root = tk.Tk()
        if self._start_minimized and _TRAY_AVAILABLE:
            # 最小化起動時（トレイ常駐のみ）は初期構築中もウィンドウを表示しない
            self.root.withdraw()
        self.root.title(t(settings.language, "app_title"))
        self._apply_window_icon()
        self._measuring_layout = True
        self._build()
        # ウィンドウ閉じは終了ではなくトレイへ格納（トレイ常駐）
        self.root.protocol("WM_DELETE_WINDOW", self._hide_to_tray)

        # ws.start() は __main__ が App 生成後（on_status 登録後）に呼ぶ（起動レース防止）
        ws.on_status = self._on_ws_status
        with self._notifier_lock:
            if ws.connected and self.notifier is not None:
                self.notifier.resume()  # 初期接続済みなら休止状態を解除
        if self.openvr_bridge is not None:
            self.openvr_bridge.set_enabled(
                bool(settings.openvr_driver_enabled),
                write_stopped=False,
            )
        self.monitor.on_target_change = self._auto_target_changed
        self._poller_thread = threading.Thread(target=self._poller, daemon=True)
        self._poller_thread.start()
        listen_activate_signal()
        self._ui_tick()

    def _apply_window_icon(self) -> None:
        """ウィンドウとタスクバーのアイコンを設定する。"""
        ico_path = asset_path("app_icon.ico")
        if ico_path.exists():
            try:
                self.root.iconbitmap(default=str(ico_path))
                self._window_icon_applied = True
                return
            except tk.TclError:
                pass
        png_path = asset_path("app_icon.png")
        if png_path.exists():
            try:
                self._window_icon_photo = tk.PhotoImage(file=str(png_path))
                self.root.iconphoto(True, self._window_icon_photo)
                self._window_icon_applied = True
            except tk.TclError:
                self._window_icon_photo = None

    def _wrist_status_text(self, lang: str) -> str:
        if not self.settings.openvr_driver_enabled:
            return t(lang, "wrist_off")
        if getattr(self, "openvr_bridge", None) is None:
            return t(lang, "wrist_preview")
        if is_driver_registered():
            return t(lang, "wrist_on")
        return t(lang, "wrist_hold")

    def _sync_wrist_labels(self, lang: str) -> None:
        status = self._wrist_status_text(lang)
        self.wrist_label.config(text=status)
        if hasattr(self, "_openvr_hint_label"):
            self._openvr_hint_label.config(text=status)

    def _post(self, fn) -> None:
        """ワーカースレッドからメインスレッド適用予定の callable を投入する。"""
        self._ui_events.put(fn)

    # --- UI 構築ヘルパー ---
    def _make_card(self, parent: tk.Misc, title: str | None = None) -> tuple[tk.Frame, tk.Label | None]:
        """角枠付きのテーマ対応カードコンテナを生成する。"""
        p = self._palette
        card = tk.Frame(
            parent,
            bg=p["card"],
            highlightbackground=p["border"],
            highlightthickness=1,
            padx=12,
            pady=10,
        )
        self._cards.append(card)
        title_label = None
        if title is not None:
            title_label = tk.Label(
                card,
                text=title,
                bg=p["card"],
                fg=p["accent_cyan"],
                font=(FONT_FAMILY, 9, "bold"),
                anchor="w",
            )
            title_label.pack(fill="x", pady=(0, 6))
            self._accent_labels.append(title_label)
        return card, title_label

    def _make_button(
        self,
        parent: tk.Misc,
        text: str,
        command,
        primary: bool = False,
        state: str = tk.NORMAL,
    ) -> tk.Button:
        """ホバー反応付きのフラットボタンを生成する。"""
        p = self._palette
        bg = p["accent_primary"] if primary else p["btn_secondary"]
        fg = "#FFFFFF" if primary else p["btn_secondary_fg"]
        hover_bg = p["accent_primary_hover"] if primary else p["btn_secondary_hover"]
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=hover_bg,
            activeforeground=fg,
            disabledforeground=p["fg_disabled"],
            relief=tk.FLAT,
            bd=0,
            padx=12,
            pady=5,
            cursor="hand2",
            font=(FONT_FAMILY, 9, "bold" if primary else "normal"),
            state=state,
        )
        self._buttons.append((btn, primary))
        btn.bind("<Enter>", lambda _e, b=btn, pr=primary: self._on_button_hover(b, pr, True))
        btn.bind("<Leave>", lambda _e, b=btn, pr=primary: self._on_button_hover(b, pr, False))
        return btn

    def _on_button_hover(self, btn: tk.Button, primary: bool, entering: bool) -> None:
        if entering and str(btn.cget("state")) == str(tk.DISABLED):
            return
        p = self._palette
        if entering:
            bg = p["accent_primary_hover"] if primary else p["btn_secondary_hover"]
        else:
            bg = p["accent_primary"] if primary else p["btn_secondary"]
        btn.configure(bg=bg)

    def _make_pill(self, parent: tk.Misc, text: str) -> tk.Label:
        """状態表示用のピル型バッジを生成する。"""
        p = self._palette
        return tk.Label(
            parent,
            text=text,
            bg=p["bg_neutral"],
            fg=p["fg_neutral"],
            font=(FONT_FAMILY, 8, "bold"),
            padx=9,
            pady=3,
        )

    def _set_pill_tone(self, label: tk.Label, tone: str) -> None:
        """ピルバッジの配色を状態トーン（ok/warn/err/neutral）に切り替える。"""
        p = self._palette
        bg, fg = {
            "ok": (p["bg_ok"], p["fg_ok"]),
            "warn": (p["bg_warn"], p["fg_warn"]),
            "err": (p["bg_err"], p["fg_err"]),
        }.get(tone, (p["bg_neutral"], p["fg_neutral"]))
        label.configure(bg=bg, fg=fg)

    def _set_status_tone(self, tone: str) -> None:
        """フッターステータス行の文字色をトーン別に変更する。"""
        self._status_tone = tone
        if getattr(self, "_styled_ui", False) is not True:
            return
        p = self._palette
        color = {
            "ok": p["status_ok"],
            "warn": p["status_warn"],
            "err": p["status_err"],
        }.get(tone, p["fg_secondary"])
        self.status_line.configure(fg=color)

    # --- スクロール制御 ---
    def _on_scroll_canvas_configure(self, event) -> None:
        if getattr(self, "_styled_ui", False) is not True:
            return
        canvas_w = max(1, event.width)
        self._scroll_canvas.itemconfigure(self._scroll_win_id, width=canvas_w)
        if canvas_w != getattr(self, "_last_wrap_w", 0):
            self._last_wrap_w = canvas_w
            scale = getattr(self, "_ui_scale", 1.0)
            card_wrap = max(140, canvas_w - int(round(48 * scale)))
            dev_wrap = max(80, (canvas_w - int(round(44 * scale))) // 2)
            for lbl in (
                self.wrist_label,
                self.fw_hint,
                self.diag_line_label,
                self._thresholds_hint_label,
                self._host_hint_label,
                self._openvr_hint_label,
                self._theme_hint_label,
            ):
                lbl.configure(wraplength=card_wrap)
            for lbl in (
                self.mdns_name_label,
                self.mdns_resolve_label,
                self.ip_match_label,
                self.verified_ip_label,
            ):
                lbl.configure(wraplength=dev_wrap)
        self._sync_scrollregion()

    def _sync_auto_start_minimized_state(self) -> None:
        """自動起動の有効状態に応じて最小化起動オプションの操作可否を同期する。"""
        if not hasattr(self, "auto_start_minimized_cb") or not hasattr(self, "auto_start_cb"):
            return
        parent_disabled = str(self.auto_start_cb.cget("state")) == str(tk.DISABLED)
        enabled = (not parent_disabled) and bool(self.auto_start_var.get())
        self.auto_start_minimized_cb.config(state=tk.NORMAL if enabled else tk.DISABLED)

    def _schedule_sync_scrollregion(self) -> None:
        if getattr(self, "_styled_ui", False) is not True:
            return
        if self._scroll_idle_id is not None:
            try:
                self.root.after_cancel(self._scroll_idle_id)
            except tk.TclError:
                pass
        try:
            self._scroll_idle_id = self.root.after_idle(self._sync_scrollregion)
        except tk.TclError:
            self._scroll_idle_id = None

    def _sync_scrollregion(self) -> None:
        self._scroll_idle_id = None
        # 初期計測中は高さ1pxのキャンバスとスクロールバー自身の要求高が交互に反映されるのを防ぐ。
        if getattr(self, "_styled_ui", False) is not True or self._measuring_layout:
            return
        try:
            if not self.root.winfo_exists():
                return
            canvas = self._scroll_canvas
            inner = self._scroll_inner
            canvas_w = max(1, canvas.winfo_width())
            canvas_h = canvas.winfo_height()
            content_h = max(1, inner.winfo_reqheight())
            canvas.configure(scrollregion=(0, 0, canvas_w, content_h))
            need_scroll = canvas_h > 1 and content_h > canvas_h + 1
            self._can_scroll = need_scroll
            if need_scroll:
                if self._scrollbar.winfo_manager() != "pack":
                    self._scrollbar.pack(side="right", fill="y", before=canvas)
            else:
                if self._scrollbar.winfo_manager() == "pack":
                    self._scrollbar.pack_forget()
                canvas.yview_moveto(0.0)
        except tk.TclError:
            return

    def _on_mousewheel(self, event) -> None:
        if getattr(self, "_styled_ui", False) is not True or not self._can_scroll:
            return
        delta = getattr(event, "delta", 0)
        if delta:
            step = -1 if delta > 0 else 1
            self._scroll_canvas.yview_scroll(step, "units")

    # --- タブ制御（開いている方のタブ見出しを大きく強調） ---
    def select_tab(self, index: int) -> None:
        """表示するタブを切り替え、選択中タブの見出しを大きく強調する。"""
        if not getattr(self, "_tab_frames", None):
            return
        idx = max(0, min(len(self._tab_frames) - 1, int(index)))
        self._active_tab = idx
        for i, frame in enumerate(self._tab_frames):
            if i == idx:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        if getattr(self, "_styled_ui", False) is True:
            # 設定タブ（idx==1）のみ保存バーを下部固定で表示する
            if idx == 1:
                if self._save_bar.winfo_manager() != "pack":
                    self._save_bar.pack(side="bottom", fill="x", before=self._scroll_host)
            else:
                if self._save_bar.winfo_manager() == "pack":
                    self._save_bar.pack_forget()
            self._scroll_canvas.yview_moveto(0.0)
            self._style_tabs()
            self._schedule_sync_scrollregion()

    def _style_tabs(self) -> None:
        if getattr(self, "_styled_ui", False) is not True:
            return
        p = self._palette
        for i, (btn, accent) in enumerate(zip(self._tab_buttons, self._tab_accents)):
            if i == self._active_tab:
                accent.configure(bg=p["tab_active_accent"])
                btn.configure(
                    bg=p["tab_active_bg"],
                    fg=p["tab_active_fg"],
                    activebackground=p["tab_active_bg"],
                    activeforeground=p["tab_active_fg"],
                    font=(FONT_FAMILY, 11, "bold"),
                    padx=20,
                    pady=8,
                )
            else:
                accent.configure(bg=p["window"])
                btn.configure(
                    bg=p["tab_inactive_bg"],
                    fg=p["tab_inactive_fg"],
                    activebackground=p["tab_inactive_hover"],
                    activeforeground=p["tab_active_fg"],
                    font=(FONT_FAMILY, 9, "normal"),
                    padx=13,
                    pady=4,
                )

    def _on_tab_hover(self, idx: int, entering: bool) -> None:
        if idx == self._active_tab or getattr(self, "_styled_ui", False) is not True:
            return
        p = self._palette
        self._tab_buttons[idx].configure(
            bg=p["tab_inactive_hover"] if entering else p["tab_inactive_bg"]
        )

    # --- テーマ切替 ---
    def set_theme_mode(self, mode: str) -> None:
        """テーマ設定（system / dark / light）を切り替えて即時反映する。"""
        normalized = mode if mode in VALID_THEMES else "system"
        self.settings = replace(self.settings, theme=normalized)
        if hasattr(self, "theme_var"):
            self.theme_var.set(normalized)
        self._apply_theme()

    def _style_theme_buttons(self) -> None:
        if getattr(self, "_styled_ui", False) is not True:
            return
        p = self._palette
        current = self.settings.theme if self.settings.theme in VALID_THEMES else "system"
        for mode, btn in self._theme_buttons.items():
            selected = mode == current
            btn.configure(
                bg=p["accent_primary"] if selected else p["btn_secondary"],
                fg="#FFFFFF" if selected else p["btn_secondary_fg"],
                activebackground=p["accent_primary_hover"] if selected else p["btn_secondary_hover"],
                activeforeground="#FFFFFF" if selected else p["btn_secondary_fg"],
                font=(FONT_FAMILY, 9, "bold" if selected else "normal"),
            )

    def _apply_theme(self) -> None:
        """現在の設定に応じたカラーパレットを全ウィジェットへ適用する。"""
        resolved = resolve_theme(self.settings.theme)
        self._resolved_theme = resolved
        p = PALETTES[resolved]
        self._palette = p
        if getattr(self, "_styled_ui", False) is not True:
            return

        self.root.configure(bg=p["window"])
        _apply_windows_titlebar_theme(self.root, resolved)

        for frame in self._window_frames:
            frame.configure(bg=p["window"])
        for frame in self._card_frames:
            frame.configure(bg=p["card"])
        for card in self._cards:
            card.configure(bg=p["card"], highlightbackground=p["border"])
        for lbl in self._accent_labels:
            lbl.configure(bg=p["card"], fg=p["accent_cyan"])
        for lbl in self._primary_labels:
            lbl.configure(bg=p["card"], fg=p["fg_primary"])
        for lbl in self._secondary_labels:
            lbl.configure(bg=p["card"], fg=p["fg_secondary"])
        for lbl in self._muted_labels:
            lbl.configure(bg=p["card"], fg=p["fg_muted"])
        for lbl in self._window_labels:
            lbl.configure(bg=p["window"], fg=p["fg_primary"])

        self._tab_content.configure(bg=p["card"], highlightbackground=p["border"])
        self._scroll_host.configure(bg=p["card"])
        self._scroll_canvas.configure(bg=p["card"])
        self._scroll_inner.configure(bg=p["card"])
        self._save_bar.configure(bg=p["card"])
        self._save_sep.configure(bg=p["border"])
        for frame in self._tab_frames:
            frame.configure(bg=p["card"])
        for wrap in self._tab_wraps:
            wrap.configure(bg=p["window"])

        for entry in self._entries:
            entry.configure(
                bg=p["input"],
                fg=p["fg_primary"],
                insertbackground=p["fg_primary"],
                highlightbackground=p["border"],
                highlightcolor=p["accent_cyan"],
            )
        for cb in self._checkbuttons:
            cb.configure(
                bg=p["card"],
                fg=p["fg_primary"],
                activebackground=p["card"],
                activeforeground=p["fg_primary"],
                selectcolor=p["input"],
                disabledforeground=p["fg_disabled"],
            )
        for btn, primary in self._buttons:
            bg = p["accent_primary"] if primary else p["btn_secondary"]
            fg = "#FFFFFF" if primary else p["btn_secondary_fg"]
            hover = p["accent_primary_hover"] if primary else p["btn_secondary_hover"]
            btn.configure(
                bg=bg,
                fg=fg,
                activebackground=hover,
                activeforeground=fg,
                disabledforeground=p["fg_disabled"],
            )

        self.diag_line_label.configure(bg=p["input"], fg=p["fg_secondary"])
        self._footer_frame.configure(bg=p["card_inner"], highlightbackground=p["border"])
        self.status_line.configure(bg=p["card_inner"])
        self._set_status_tone(self._status_tone)
        self._set_pill_tone(self.conn_label, self._conn_tone)
        self._set_pill_tone(self.ws_label, self._ws_tone)

        self.progress.set_palette(p)
        with self._snap_lock:
            snap = self._snapshot
        soc = snap.soc if snap else None
        state = snap.state if snap else STATE_UNSET
        _, _, val_color = _soc_gauge_colors(soc, state, p)
        self.battery_label.configure(bg=p["card"], fg=val_color)

        self._style_tabs()
        self._style_theme_buttons()

    # --- UI 構築 ---
    def _build(self) -> None:
        lang = self.settings.language
        p = self._palette
        self._styled_ui = True
        self._cards: list[tk.Frame] = []
        self._window_frames: list[tk.Frame] = []
        self._card_frames: list[tk.Frame] = []
        self._accent_labels: list[tk.Label] = []
        self._primary_labels: list[tk.Label] = []
        self._secondary_labels: list[tk.Label] = []
        self._muted_labels: list[tk.Label] = []
        self._window_labels: list[tk.Label] = []
        self._entries: list[tk.Entry] = []
        self._checkbuttons: list[tk.Checkbutton] = []
        self._buttons: list[tuple[tk.Button, bool]] = []
        self._tab_wraps: list[tk.Frame] = []
        self._tab_accents: list[tk.Frame] = []
        self._tab_buttons: list[tk.Button] = []
        self._tab_frames: list[tk.Frame] = []
        self._theme_buttons: dict[str, tk.Button] = {}

        self.root.configure(bg=p["window"])

        try:
            scale = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        except tk.TclError:
            scale = 1.0
        self._ui_scale = scale

        container = tk.Frame(self.root, bg=p["window"], padx=14, pady=12)
        container.pack(fill="both", expand=True)
        self._window_frames.append(container)

        # 1. ヘッダーバー（上部固定）
        header = tk.Frame(container, bg=p["window"])
        header.pack(side="top", fill="x", pady=(0, 8))
        self._window_frames.append(header)

        header_left = tk.Frame(header, bg=p["window"])
        header_left.pack(side="left", fill="x", expand=True)
        self._window_frames.append(header_left)

        png_path = asset_path("app_icon.png")
        if png_path.exists():
            try:
                if _PIL_AVAILABLE:
                    icon_sz = max(20, int(round(22 * scale)))
                    with Image.open(png_path) as im:
                        resized = im.resize((icon_sz, icon_sz), Image.Resampling.LANCZOS)
                        self._header_icon_photo = ImageTk.PhotoImage(resized)
                else:
                    self._header_icon_photo = tk.PhotoImage(file=str(png_path)).subsample(10, 10)
                icon_lbl = tk.Label(header_left, image=self._header_icon_photo, bg=p["window"])
                icon_lbl.pack(side="left", padx=(0, 8))
                self._window_labels.append(icon_lbl)
            except (OSError, tk.TclError):
                self._header_icon_photo = None

        self._header_title_label = tk.Label(
            header_left,
            text=t(lang, "app_title"),
            bg=p["window"],
            fg=p["fg_primary"],
            font=(FONT_FAMILY, 12, "bold"),
            anchor="w",
        )
        self._header_title_label.pack(side="left", fill="x")
        self._window_labels.append(self._header_title_label)

        self.lang_button = self._make_button(
            header, t(lang, "button_language"), self.toggle_language
        )
        self.lang_button.pack(side="right")

        # 2. 常時表示ヒーローバッテリーカード（上部固定）
        hero, _ = self._make_card(container)
        hero.pack(side="top", fill="x", pady=(0, 10))

        hero_top = tk.Frame(hero, bg=p["card"])
        hero_top.pack(fill="x")
        hero_top.columnconfigure(0, minsize=int(round(108 * scale)))
        hero_top.columnconfigure(1, weight=1)
        self._card_frames.append(hero_top)

        soc_box = tk.Frame(hero_top, bg=p["card"])
        soc_box.grid(row=0, column=0, sticky="nw", padx=(0, 12))
        self._card_frames.append(soc_box)

        self.battery_label = tk.Label(
            soc_box,
            text="--%",
            bg=p["card"],
            fg=p["fg_muted"],
            font=(FONT_FAMILY, 26, "bold"),
            anchor="w",
        )
        self.battery_label.pack(anchor="w")

        self._soc_sub_label = tk.Label(
            soc_box,
            text=t(lang, "battery_no_data"),
            bg=p["card"],
            fg=p["fg_muted"],
            font=(FONT_FAMILY, 8),
            anchor="w",
        )
        self._soc_sub_label.pack(anchor="w")
        self._muted_labels.append(self._soc_sub_label)

        gauge_col = tk.Frame(hero_top, bg=p["card"])
        gauge_col.grid(row=0, column=1, sticky="nsew")
        self._card_frames.append(gauge_col)

        gauge_header = tk.Frame(gauge_col, bg=p["card"])
        gauge_header.pack(fill="x", pady=(2, 4))
        self._card_frames.append(gauge_header)

        self._hero_name_label = tk.Label(
            gauge_header,
            text=t(lang, "device_short_name"),
            bg=p["card"],
            fg=p["fg_secondary"],
            font=(FONT_FAMILY, 10, "bold"),
            anchor="w",
        )
        self._hero_name_label.pack(side="left")
        self._secondary_labels.append(self._hero_name_label)

        self.updated_label = tk.Label(
            gauge_header,
            text=t(lang, "last_update") + ": -",
            bg=p["card"],
            fg=p["fg_muted"],
            font=(FONT_FAMILY, 8),
            anchor="e",
        )
        self.updated_label.pack(side="right")
        self._muted_labels.append(self.updated_label)

        self.progress = BatteryGauge(gauge_col, width=300)
        self.progress.pack(fill="x", expand=True)
        self.progress.set_palette(p)
        self.progress.set_reading(None, STATE_UNSET, self.settings.thresholds)

        self._thresholds_summary_label = tk.Label(
            gauge_col,
            text=_alerts_summary_text(lang, self.settings.thresholds),
            bg=p["card"],
            fg=p["fg_muted"],
            font=(FONT_FAMILY, 8),
            anchor="w",
        )
        self._thresholds_summary_label.pack(fill="x", pady=(2, 0))
        self._muted_labels.append(self._thresholds_summary_label)

        # ステータスバッジ行
        badge_row = tk.Frame(hero, bg=p["card"])
        badge_row.pack(fill="x", pady=(8, 8))
        self._card_frames.append(badge_row)

        self.conn_label = self._make_pill(badge_row, t(lang, "state_unset"))
        self.conn_label.pack(side="left", padx=(0, 6))
        self.ws_label = self._make_pill(badge_row, t(lang, "xsoverlay_stopped"))
        self.ws_label.pack(side="left", padx=(0, 6))
        self._set_pill_tone(self.ws_label, self._ws_tone)

        # クイックアクションバー
        action_row = tk.Frame(hero, bg=p["card"])
        action_row.pack(fill="x")
        self._card_frames.append(action_row)

        self.conn_btn = self._make_button(
            action_row, t(lang, "button_conn_test"), self.test_connection
        )
        self.conn_btn.pack(side="left", padx=(0, 6))
        self.notify_btn = self._make_button(
            action_row, t(lang, "button_notify_test"), self.test_notification
        )
        self.notify_btn.pack(side="left", padx=(0, 6))
        self.settings_button = self._make_button(
            action_row, t(lang, "button_open_settings"), self.open_settings, state=tk.DISABLED
        )
        self.settings_button.pack(side="right")

        # 3. フッターステータスバー（下部固定：必ず先に pack して縮み時にも押し出されないようにする）
        wrap_w = int(round(460 * scale))
        dev_wrap_w = int(round(220 * scale))

        self._footer_frame = tk.Frame(
            container,
            bg=p["card_inner"],
            highlightbackground=p["border"],
            highlightthickness=1,
            padx=10,
            pady=6,
        )
        self._footer_frame.pack(side="bottom", fill="x")
        self.status_line = tk.Label(
            self._footer_frame,
            text="",
            bg=p["card_inner"],
            fg=p["fg_secondary"],
            font=(FONT_FAMILY, 8),
            anchor="w",
            justify="left",
            wraplength=wrap_w,
        )
        self.status_line.pack(fill="x")
        self._footer_frame.bind(
            "<Configure>",
            lambda e: self._on_footer_configure(e.width),
        )

        # 4. カスタムタブバー（開いている方のタブ見出しを大きく強調）＋スクロール可能なタブ本体
        self._tab_bar = tk.Frame(container, bg=p["window"])
        self._tab_bar.pack(side="top", fill="x")
        self._window_frames.append(self._tab_bar)

        self._tab_content = tk.Frame(
            container,
            bg=p["card"],
            highlightbackground=p["border"],
            highlightthickness=1,
            padx=10,
            pady=10,
        )
        self._tab_content.pack(side="top", fill="both", expand=True, pady=(0, 8))

        # 設定タブ下部固定の保存バー（select_tab(1) 時のみ表示）
        self._save_bar = tk.Frame(self._tab_content, bg=p["card"])
        self._save_sep = tk.Frame(self._save_bar, height=1, bg=p["border"])
        self._save_sep.pack(fill="x", pady=(6, 8))
        self.save_btn = self._make_button(
            self._save_bar, t(lang, "button_save"), self.save, primary=True
        )
        self.save_btn.pack(side="right")

        # スクロール可能ホスト
        self._scroll_host = tk.Frame(self._tab_content, bg=p["card"])
        self._scroll_host.pack(side="top", fill="both", expand=True)
        self._scroll_canvas = tk.Canvas(
            self._scroll_host, bg=p["card"], highlightthickness=0, bd=0, width=1, height=1
        )
        self._scrollbar = tk.Scrollbar(
            self._scroll_host, orient="vertical", command=self._scroll_canvas.yview
        )
        self._scroll_canvas.configure(yscrollcommand=self._scrollbar.set)
        self._scroll_canvas.pack(side="left", fill="both", expand=True)

        self._scroll_inner = tk.Frame(self._scroll_canvas, bg=p["card"])
        self._scroll_win_id = self._scroll_canvas.create_window(
            (0, 0), window=self._scroll_inner, anchor="nw"
        )
        self._scroll_canvas.bind("<Configure>", self._on_scroll_canvas_configure)
        self._scroll_inner.bind("<Configure>", lambda _e: self._sync_scrollregion())
        self.root.bind("<MouseWheel>", self._on_mousewheel)

        for idx, key in enumerate(("tab_overview", "tab_settings")):
            wrap = tk.Frame(self._tab_bar, bg=p["window"])
            wrap.pack(side="left", anchor="s", padx=(0, 6))
            self._tab_wraps.append(wrap)

            accent = tk.Frame(wrap, height=3, bg=p["window"])
            accent.pack(fill="x")
            self._tab_accents.append(accent)

            tbtn = tk.Button(
                wrap,
                text=t(lang, key),
                command=lambda i=idx: self.select_tab(i),
                relief=tk.FLAT,
                bd=0,
                cursor="hand2",
            )
            tbtn.pack(fill="x")
            tbtn.bind("<Enter>", lambda _e, i=idx: self._on_tab_hover(i, True))
            tbtn.bind("<Leave>", lambda _e, i=idx: self._on_tab_hover(i, False))
            self._tab_buttons.append(tbtn)

            page = tk.Frame(self._scroll_inner, bg=p["card"])
            self._tab_frames.append(page)

        tab_overview, tab_settings = self._tab_frames

        # --- タブ1: 状態・詳細 ---
        dev_card, self._section_device = self._make_card(tab_overview, t(lang, "section_device"))
        dev_card.pack(fill="x", pady=(0, 8))

        dev_grid = tk.Frame(dev_card, bg=p["card"])
        dev_grid.pack(fill="x")
        dev_grid.columnconfigure(0, weight=1, uniform="dev")
        dev_grid.columnconfigure(1, weight=1, uniform="dev")
        self._card_frames.append(dev_grid)

        label_kw = {
            "bg": p["card"],
            "fg": p["fg_secondary"],
            "font": (FONT_FAMILY, 9),
            "anchor": "w",
            "justify": "left",
        }
        self.mdns_name_label = tk.Label(
            dev_grid, text=t(lang, "mdns_name") + ": -", wraplength=dev_wrap_w, **label_kw
        )
        self.mdns_name_label.grid(row=0, column=0, sticky="w", padx=(0, 8), pady=2)
        self.mdns_resolve_label = tk.Label(
            dev_grid, text=t(lang, "mdns_resolve_none"), wraplength=dev_wrap_w, **label_kw
        )
        self.mdns_resolve_label.grid(row=0, column=1, sticky="w", pady=2)

        self.ip_match_label = tk.Label(
            dev_grid, text=t(lang, "ip_unknown"), wraplength=dev_wrap_w, **label_kw
        )
        self.ip_match_label.grid(row=1, column=0, sticky="w", padx=(0, 8), pady=2)
        self.verified_ip_label = tk.Label(
            dev_grid, text=t(lang, "verified_ip") + ": -", wraplength=dev_wrap_w, **label_kw
        )
        self.verified_ip_label.grid(row=1, column=1, sticky="w", pady=2)

        self._secondary_labels.extend([
            self.mdns_name_label,
            self.mdns_resolve_label,
            self.ip_match_label,
            self.verified_ip_label,
        ])

        self.wrist_label = tk.Label(
            dev_card, text="", wraplength=wrap_w, bg=p["card"], fg=p["fg_muted"],
            font=(FONT_FAMILY, 8), anchor="w", justify="left",
        )
        self.wrist_label.pack(fill="x", pady=(4, 1))
        self._muted_labels.append(self.wrist_label)

        # ファームウェアカード
        fw_card, self._section_fw = self._make_card(tab_overview, t(lang, "section_fw"))
        fw_card.pack(fill="x", pady=(0, 8))

        self.fw_current = tk.Label(fw_card, text=t(lang, "fw_current") + ": -", **label_kw)
        self.fw_current.pack(fill="x", pady=1)
        self.fw_hint = tk.Label(
            fw_card, text=t(lang, "fw_hint"), wraplength=int(round(300 * scale)), **label_kw
        )
        self.fw_hint.pack(fill="x", pady=1)
        self._secondary_labels.extend([self.fw_current, self.fw_hint])

        fw_actions = tk.Frame(fw_card, bg=p["card"])
        fw_actions.pack(fill="x", pady=(5, 0))
        self._card_frames.append(fw_actions)
        self.discord_btn = self._make_button(
            fw_actions, t(lang, "button_discord"), lambda: self._open_fw_link(DISCORD_URL)
        )
        self.discord_btn.pack(side="left")
        self.guide_btn = self._make_button(
            fw_actions, t(lang, "button_fw_guide"), lambda: self._open_fw_link(FW_GUIDE_URL)
        )
        self.guide_btn.pack(side="left", padx=(8, 0))

        # 診断カード
        diag_card, self.diag_header_label = self._make_card(tab_overview, t(lang, "diag_header"))
        diag_card.pack(fill="x")
        self.diag_line_label = tk.Label(
            diag_card,
            text="-",
            bg=p["input"],
            fg=p["fg_secondary"],
            font=(FONT_MONO, 8),
            anchor="w",
            justify="left",
            wraplength=wrap_w,
            padx=8,
            pady=6,
        )
        self.diag_line_label.pack(fill="x")

        # --- タブ2: 設定 ---
        conn_card, self._section_connection = self._make_card(tab_settings, t(lang, "section_connection"))
        conn_card.pack(fill="x", pady=(0, 8))

        entry_kw = {
            "bg": p["input"],
            "fg": p["fg_primary"],
            "insertbackground": p["fg_primary"],
            "relief": tk.FLAT,
            "highlightbackground": p["border"],
            "highlightcolor": p["accent_cyan"],
            "highlightthickness": 1,
            "font": (FONT_FAMILY, 9),
        }

        conn_grid = tk.Frame(conn_card, bg=p["card"])
        conn_grid.pack(fill="x")
        conn_grid.columnconfigure(1, weight=1)
        self._card_frames.append(conn_grid)

        self.thresholds_label = tk.Label(conn_grid, text=t(lang, "thresholds"), **label_kw)
        self.thresholds_label.grid(row=0, column=0, sticky="w", padx=(0, 10), pady=3)
        self.threshold_var = tk.StringVar(value=", ".join(str(x) for x in self.settings.thresholds))
        th_entry = tk.Entry(conn_grid, textvariable=self.threshold_var, width=18, **entry_kw)
        th_entry.grid(row=0, column=1, sticky="we", pady=3)
        self._thresholds_hint_label = tk.Label(
            conn_grid,
            text=t(lang, "thresholds_hint"),
            bg=p["card"],
            fg=p["fg_muted"],
            font=(FONT_FAMILY, 8),
            anchor="w",
            wraplength=wrap_w,
        )
        self._thresholds_hint_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 6))

        self.device_host_label = tk.Label(conn_grid, text=t(lang, "device_host"), **label_kw)
        self.device_host_label.grid(row=2, column=0, sticky="w", padx=(0, 10), pady=3)
        self.host_var = tk.StringVar(value=self.settings.device_host)
        host_entry = tk.Entry(conn_grid, textvariable=self.host_var, width=22, **entry_kw)
        host_entry.grid(row=2, column=1, sticky="we", pady=3)
        self._host_hint_label = tk.Label(
            conn_grid,
            text=t(lang, "host_hint"),
            bg=p["card"],
            fg=p["fg_muted"],
            font=(FONT_FAMILY, 8),
            anchor="w",
            wraplength=wrap_w,
        )
        self._host_hint_label.grid(row=3, column=0, columnspan=2, sticky="w")

        self._secondary_labels.extend([self.thresholds_label, self.device_host_label])
        self._muted_labels.extend([self._thresholds_hint_label, self._host_hint_label])
        self._entries.extend([th_entry, host_entry])

        opt_card, self._section_options = self._make_card(tab_settings, t(lang, "section_options"))
        opt_card.pack(fill="x")

        cb_kw = {
            "bg": p["card"],
            "fg": p["fg_primary"],
            "activebackground": p["card"],
            "activeforeground": p["fg_primary"],
            "selectcolor": p["input"],
            "disabledforeground": p["fg_disabled"],
            "font": (FONT_FAMILY, 9),
            "anchor": "w",
            "highlightthickness": 0,
        }
        self.auto_start_var = tk.BooleanVar(value=self.settings.auto_start)
        self.auto_start_cb = tk.Checkbutton(
            opt_card,
            text=t(lang, "auto_start"),
            variable=self.auto_start_var,
            command=self._sync_auto_start_minimized_state,
            **cb_kw,
        )
        self.auto_start_cb.pack(fill="x", pady=2)

        self.auto_start_minimized_var = tk.BooleanVar(value=self.settings.auto_start_minimized)
        self.auto_start_minimized_cb = tk.Checkbutton(
            opt_card,
            text=t(lang, "auto_start_minimized"),
            variable=self.auto_start_minimized_var,
            **cb_kw,
        )
        self.auto_start_minimized_cb.pack(fill="x", padx=(20, 0), pady=(0, 2))

        self.openvr_var = tk.BooleanVar(value=self.settings.openvr_driver_enabled)
        self.openvr_cb = tk.Checkbutton(
            opt_card, text=t(lang, "openvr_enable"), variable=self.openvr_var, **cb_kw
        )
        self.openvr_cb.pack(fill="x", pady=(4, 0))
        self._openvr_hint_label = tk.Label(
            opt_card,
            text="",
            bg=p["card"],
            fg=p["fg_muted"],
            font=(FONT_FAMILY, 8),
            anchor="w",
            justify="left",
            wraplength=wrap_w,
        )
        self._openvr_hint_label.pack(fill="x", padx=(20, 0), pady=(1, 4))
        self._muted_labels.append(self._openvr_hint_label)

        self._checkbuttons.extend([
            self.auto_start_cb,
            self.auto_start_minimized_cb,
            self.openvr_cb,
        ])
        self._sync_auto_start_minimized_state()

        # テーマ切替行（システムに合わせる / ダーク / ライト）
        theme_row = tk.Frame(opt_card, bg=p["card"])
        theme_row.pack(fill="x", pady=(2, 2))
        self._card_frames.append(theme_row)

        self.theme_label = tk.Label(theme_row, text=t(lang, "theme"), **label_kw)
        self.theme_label.pack(side="left", padx=(0, 10))
        self._secondary_labels.append(self.theme_label)

        self.theme_var = tk.StringVar(value=self.settings.theme)
        theme_seg = tk.Frame(theme_row, bg=p["card"])
        theme_seg.pack(side="left", fill="x")
        self._card_frames.append(theme_seg)

        for mode in VALID_THEMES:
            t_btn = tk.Button(
                theme_seg,
                text=t(lang, f"theme_{mode}"),
                command=lambda m=mode: self.set_theme_mode(m),
                relief=tk.FLAT,
                bd=0,
                padx=10,
                pady=4,
                cursor="hand2",
                font=(FONT_FAMILY, 9),
            )
            t_btn.pack(side="left", padx=(0, 6))
            self._theme_buttons[mode] = t_btn

        self._theme_hint_label = tk.Label(
            opt_card,
            text=t(lang, "theme_hint"),
            bg=p["card"],
            fg=p["fg_muted"],
            font=(FONT_FAMILY, 8),
            anchor="w",
            wraplength=wrap_w,
        )
        self._theme_hint_label.pack(fill="x", pady=(2, 0))
        self._muted_labels.append(self._theme_hint_label)

        self._apply_language()
        self._apply_theme()

        # 両タブの理想サイズを計測しつつ、作業領域内に制限して初期サイズと最小サイズを分離する
        self.select_tab(1)
        self.root.update_idletasks()
        self._scroll_canvas.configure(
            width=max(1, self._scroll_inner.winfo_reqwidth()),
            height=max(1, self._scroll_inner.winfo_reqheight()),
        )
        self.root.update_idletasks()
        ideal_w_1 = self.root.winfo_reqwidth()
        ideal_h_1 = self.root.winfo_reqheight()

        self.select_tab(0)
        self.root.update_idletasks()
        self._scroll_canvas.configure(
            width=max(1, self._scroll_inner.winfo_reqwidth()),
            height=max(1, self._scroll_inner.winfo_reqheight()),
        )
        self.root.update_idletasks()
        ideal_w_0 = self.root.winfo_reqwidth()
        ideal_h_0 = self.root.winfo_reqheight()

        # スクロール可能状態に戻し、保存バー表示時の固定高さを計測して本文操作領域を確保する
        self._scroll_canvas.configure(width=1, height=1)
        self.select_tab(1)
        self.root.update_idletasks()
        fixed_h_1 = self.root.winfo_reqheight()
        self.select_tab(0)
        self.root.update_idletasks()

        work_w, work_h = _work_area_size(self.root)
        max_w = max(360, work_w - int(round(28 * scale)))
        max_h = max(360, work_h - int(round(64 * scale)))

        init_w = min(max_w, max(int(round(560 * scale)), ideal_w_0, ideal_w_1))
        init_h = min(max_h, max(int(round(500 * scale)), ideal_h_0, ideal_h_1))
        min_w = min(init_w, max(360, int(round(440 * scale))))
        min_body_h = int(round(96 * scale))
        min_h = min(init_h, max(int(round(420 * scale)), fixed_h_1 + min_body_h))

        self.root.minsize(min_w, min_h)
        self.root.geometry(f"{init_w}x{init_h}")
        self.root.update_idletasks()
        self._measuring_layout = False
        self._sync_scrollregion()

    def _on_footer_configure(self, width: int) -> None:
        if getattr(self, "_styled_ui", False) is not True:
            return
        scale = getattr(self, "_ui_scale", 1.0)
        wrap_w = max(140, width - int(round(24 * scale)))
        if wrap_w != getattr(self, "_last_footer_wrap_w", 0):
            self._last_footer_wrap_w = wrap_w
            self.status_line.configure(wraplength=wrap_w)

    def _apply_language(self) -> None:
        """言語切替時に全ラベル・トレイメニューを再適用する。"""
        lang = self.settings.language
        self.root.title(t(lang, "app_title"))
        self._sync_wrist_labels(lang)
        if hasattr(self, "openvr_cb"):
            self.openvr_cb.config(text=t(lang, "openvr_enable"))
        self.thresholds_label.config(text=t(lang, "thresholds"))
        self.device_host_label.config(text=t(lang, "device_host"))
        self.auto_start_cb.config(text=t(lang, "auto_start"))
        if hasattr(self, "auto_start_minimized_cb"):
            self.auto_start_minimized_cb.config(text=t(lang, "auto_start_minimized"))
        self.conn_btn.config(text=t(lang, "button_conn_test"))
        self.notify_btn.config(text=t(lang, "button_notify_test"))
        self.fw_hint.config(text=t(lang, "fw_hint"))
        self.discord_btn.config(text=t(lang, "button_discord"))
        self.guide_btn.config(text=t(lang, "button_fw_guide"))
        self.save_btn.config(text=t(lang, "button_save"))
        self.lang_button.config(text=t(lang, "button_language"))
        self.settings_button.config(text=t(lang, "button_open_settings"))
        self.diag_header_label.config(text=t(lang, "diag_header"))
        self.ws_label.config(
            text=t(lang, "xsoverlay_running" if self.ws.connected else "xsoverlay_stopped")
        )
        status_key = getattr(self, "_status_key", None)
        if status_key and hasattr(self, "status_line"):
            self.status_line.config(text=t(lang, status_key))

        if getattr(self, "_styled_ui", False) is True:
            self._header_title_label.config(text=t(lang, "app_title"))
            self._hero_name_label.config(text=t(lang, "device_short_name"))
            self._thresholds_summary_label.config(
                text=_alerts_summary_text(lang, self.settings.thresholds)
            )
            self._tab_buttons[0].config(text=t(lang, "tab_overview"))
            self._tab_buttons[1].config(text=t(lang, "tab_settings"))
            if self._section_device is not None:
                self._section_device.config(text=t(lang, "section_device"))
            if self._section_fw is not None:
                self._section_fw.config(text=t(lang, "section_fw"))
            if self._section_connection is not None:
                self._section_connection.config(text=t(lang, "section_connection"))
            if self._section_options is not None:
                self._section_options.config(text=t(lang, "section_options"))
            self._thresholds_hint_label.config(text=t(lang, "thresholds_hint"))
            self._host_hint_label.config(text=t(lang, "host_hint"))
            self.theme_label.config(text=t(lang, "theme"))
            for mode, btn in self._theme_buttons.items():
                btn.config(text=t(lang, f"theme_{mode}"))
            self._theme_hint_label.config(text=t(lang, "theme_hint"))
            self._set_pill_tone(self.ws_label, "ok" if self.ws.connected else "warn")
            with self._snap_lock:
                snap = self._snapshot
                pending = self._target_pending
            if not pending and snap is not None:
                self._render_snapshot(snap, lang)
            else:
                self._render_empty_snapshot(lang)
            if self._tray is not None and getattr(self._tray, "visible", False):
                try:
                    self._tray.title = self._tray_title(lang, getattr(self, "_tray_soc", None))
                    self._tray.update_menu()
                except (OSError, RuntimeError):
                    pass
            self._schedule_sync_scrollregion()
        else:
            # テスト用の最小モック互換
            self.battery_label.config(text=t(lang, "battery"))

    def toggle_language(self) -> None:
        self.settings = replace(
            self.settings,
            language="en" if self.settings.language == "ja" else "ja",
        )
        self._apply_language()
        self._last_display = float("-inf")

    # --- 背景スレッド ---
    def _auto_target_changed(self) -> None:
        # 自動検出先が変わったら、新しい機器への通信より先に旧残量を消す。
        with self._snap_lock:
            if self._applied_generation != self._requested_generation:
                return
            self._snapshot = BatterySnapshot(None, None, None, STATE_UNSET)
            if self.openvr_bridge is not None:
                self.openvr_bridge.publish_snapshot(self._snapshot, now_mono=self.monitor.clock_now())
        self._post(self._refresh_auto_target)

    def _refresh_auto_target(self) -> None:
        self._last_display = float("-inf")
        with self._snap_lock:
            snap = self._snapshot
        if snap is None or snap.soc is None:
            self._clear_target_display()

    def _clear_target_display(self) -> None:
        self._render_empty_snapshot(self.settings.language)
        self._last_display = float("-inf")
        if self._tray is not None and self._tray.visible:
            try:
                self._tray.icon = self._tray_image(None)
                self._tray.title = self._tray_title(self.settings.language, None)
                self._tray_soc = None
            except (OSError, RuntimeError):
                pass

    def _poller(self) -> None:
        while not self._stop.is_set():
            try:
                command = self._commands.get(timeout=1)
            except queue.Empty:
                command = _POLL_TIMEOUT
            if self._stop.is_set():
                break
            if isinstance(command, _PollerCommand) and command.kind == "stop":
                break
            if command is None:
                if self._stop.is_set():
                    break
                continue
            is_apply = isinstance(command, _PollerCommand) and command.kind == "apply_settings"
            is_legacy_callable = (not isinstance(command, _PollerCommand)) and callable(command)
            is_test = (command == "test") or (isinstance(command, _PollerCommand) and command.kind == "test")
            is_timeout = command is _POLL_TIMEOUT
            if not (is_timeout or is_test or is_apply or is_legacy_callable):
                continue
            if is_apply:
                command()
                if self._stop.is_set():
                    break
            elif is_legacy_callable:
                command()
                if self._stop.is_set():
                    break
            testing = is_test
            snap = self.monitor.test_fetch_now() if testing else self.monitor.tick()
            if self._stop.is_set():
                break
            with self._snap_lock:
                # 公開直前の世代確認と書き込みを保存側の無効化と直列化する。
                applied_gen = self._applied_generation
                if applied_gen != self._requested_generation:
                    if testing:
                        self._post(lambda: self.conn_btn.config(state=tk.NORMAL))
                    continue
                self._snapshot = snap
                openvr_bridge = getattr(self, "openvr_bridge", None)
                if openvr_bridge is not None:
                    openvr_bridge.publish_snapshot(snap, now_mono=self.monitor.clock_now())
            if testing:
                self._post(lambda state=snap.state: self._show_test(state))
            if is_apply or is_legacy_callable:
                self._post(lambda gen=applied_gen: self._target_applied(gen))
            if snap.notification_level is not None:
                with self._notifier_lock:
                    notifier_ref = self.notifier
                lang = self.settings.language
                ok = False
                try:
                    ok = bool(
                        self.ws.send_notification(
                            t(lang, "notify_battery_low", level=snap.notification_level)
                        )
                    )
                except Exception:
                    ok = False
                finally:
                    # 送信成功時のみ fired 確定。失敗・例外時は未送信扱いで再提示
                    with self._notifier_lock:
                        if notifier_ref is not None and notifier_ref is self.notifier:
                            if ok:
                                notifier_ref.confirm()
                            else:
                                notifier_ref.rollback()
            if snap.settings_alert:  # FW更新+設定名空/変更は1回だけ復旧案内（⑤）
                with self._notifier_lock:
                    sn_ref = self.monitor.settings_notifier
                ok = False
                try:
                    ok = bool(
                        self.ws.send_notification(
                            t(self.settings.language, "notify_settings_name_changed")
                        )
                    )
                except Exception:
                    ok = False
                finally:
                    with self._notifier_lock:
                        if sn_ref is not None and sn_ref is self.monitor.settings_notifier:
                            if ok:
                                sn_ref.confirm_alert()
                            else:
                                sn_ref.cancel_alert()

    def _target_applied(self, generation):
        with self._snap_lock:
            if generation != self._requested_generation:
                return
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

    def _render_empty_snapshot(self, lang: str) -> None:
        self.fw_current.config(text=t(lang, "fw_current") + ": -")
        self.progress["value"] = 0
        self.battery_label.config(text="--%", fg=self._palette["fg_muted"])
        self._soc_sub_label.config(text=t(lang, "battery_no_data"))
        if isinstance(getattr(self, "progress", None), BatteryGauge):
            self.progress.set_reading(None, STATE_UNSET, self.settings.thresholds)
        self.conn_label.config(text=t(lang, "state_unset"))
        self._conn_tone = "neutral"
        self._set_pill_tone(self.conn_label, "neutral")
        self.updated_label.config(text=t(lang, "last_update") + ": -")
        self.mdns_name_label.config(text=t(lang, "mdns_name") + ": -")
        self.mdns_resolve_label.config(text=t(lang, "mdns_resolve_none"))
        self.ip_match_label.config(text=t(lang, "ip_unknown"))
        self.verified_ip_label.config(text=t(lang, "verified_ip") + ": -")
        self.diag_line_label.config(text="-")

    def _render_snapshot(self, snap: BatterySnapshot, lang: str) -> None:
        if getattr(self, "_styled_ui", False) is True:
            if snap.soc is not None:
                self.progress["value"] = snap.soc
                _, _, val_color = _soc_gauge_colors(snap.soc, snap.state, self._palette)
                self.battery_label.config(text=f"{snap.soc}%", fg=val_color)
                self._soc_sub_label.config(
                    text=t(lang, "battery_retained") if snap.state == STATE_FAILED else ""
                )
            else:
                self.progress["value"] = 0
                self.battery_label.config(text="--%", fg=self._palette["fg_muted"])
                self._soc_sub_label.config(text=t(lang, "battery_no_data"))
        else:
            if snap.soc is not None:
                # 失効前の保持残量（STATE_FAILED含む）も言語切替後に再描画する
                self.progress["value"] = snap.soc
                self.battery_label.config(
                    text=f"{t(lang, 'battery')}: {snap.soc}%"
                    + (f" (FW {snap.version})" if snap.version else "")
                )
            else:
                self.progress["value"] = 0
                self.battery_label.config(text=f"{t(lang, 'battery')}: -")

        if isinstance(getattr(self, "progress", None), BatteryGauge):
            self.progress.set_reading(snap.soc, snap.state, self.settings.thresholds)

        state_text = {
            STATE_OK: t(lang, "state_ok"),
            STATE_FAILED: t(lang, "state_failed"),
            STATE_EXPIRED: t(lang, "state_expired"),
            STATE_UNSET: t(lang, "state_unset"),
        }[snap.state]
        self.conn_label.config(text=state_text)
        self._conn_tone = {
            STATE_OK: "ok",
            STATE_FAILED: "warn",
            STATE_EXPIRED: "err",
            STATE_UNSET: "neutral",
        }[snap.state]
        if getattr(self, "_styled_ui", False) is True:
            self._set_pill_tone(self.conn_label, self._conn_tone)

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
        # 診断行（表示中の値のみ。秘密情報・生値を含めない）
        self.diag_line_label.config(text=" | ".join([
            state_text,
            t(lang, "xsoverlay_running" if self.ws.connected else "xsoverlay_stopped"),
            ip_text,
        ]))

    def _ui_tick(self) -> None:
        stop = getattr(self, "_stop", None)
        if stop is not None and stop.is_set():
            return
        try:
            lang = self.settings.language
            # ワーカー/pystrayスレッドの結果をメインスレッドで適用する
            while True:
                try:
                    fn = self._ui_events.get_nowait()
                except queue.Empty:
                    break
                try:
                    fn()
                except Exception:
                    pass
            try:
                if poll_activate_signal():
                    self._want_show.set()
            except Exception:
                pass
            if self._want_show.is_set():
                self._want_show.clear()
                self.root.deiconify()
                if getattr(self, "_styled_ui", False) is True:
                    _apply_windows_titlebar_theme(self.root, self._resolved_theme)
                    self._schedule_sync_scrollregion()
                self.root.lift()
                try:
                    self.root.attributes("-topmost", True)
                    self.root.attributes("-topmost", False)
                    self.root.focus_force()
                except (AttributeError, tk.TclError):
                    pass
            if self._want_quit.is_set():
                self.root.quit()
                return

            now = time.monotonic()
            # 「システムに合わせる」設定時は OS テーマ切替に自動追従する（1秒間隔で判定）
            if getattr(self, "_styled_ui", False) is True and self.settings.theme == "system":
                if now - getattr(self, "_last_theme_check", 0.0) >= 1.0:
                    self._last_theme_check = now
                    if detect_system_theme() != self._resolved_theme:
                        self._apply_theme()

            with self._snap_lock:
                snap = self._snapshot
                pending = getattr(self, "_target_pending", False)
            if not pending and snap is not None and now - self._last_display >= self.settings.display_interval_seconds:
                self._last_display = now
                self._render_snapshot(snap, lang)

            # トレイ残量更新（メインスレッド経路。可視化直後や変化時に即同期）
            if (
                not pending
                and snap is not None
                and self._tray is not None
                and getattr(self._tray, "visible", False)
                and snap.soc != getattr(self, "_tray_soc", None)
            ):
                try:
                    self._tray.icon = self._tray_image(snap.soc)
                    self._tray.title = self._tray_title(lang, snap.soc)
                    self._tray_soc = snap.soc
                except (OSError, RuntimeError):
                    pass

            self.ws_label.config(
                text=t(lang, "xsoverlay_running" if self.ws.connected else "xsoverlay_stopped")
            )
            self._ws_tone = "ok" if self.ws.connected else "warn"
            if getattr(self, "_styled_ui", False) is True:
                self._set_pill_tone(self.ws_label, self._ws_tone)

        finally:
            if (stop is None or not stop.is_set()) and not self._want_quit.is_set():
                if getattr(self, "_ui_tick_id", None) is not None:
                    try:
                        self.root.after_cancel(self._ui_tick_id)
                    except tk.TclError:
                        pass
                try:
                    self._ui_tick_id = self.root.after(_UI_TICK_INTERVAL_MS, self._ui_tick)
                except tk.TclError:
                    self._ui_tick_id = None

    # --- アクション（UIスレッドで同期I/Oしない。ワーカースレッド＋queue適用） ---
    def test_connection(self) -> None:
        self.conn_btn.config(state=tk.DISABLED)
        self._commands.put(_PollerCommand("test"))

    def _show_test(self, state: str) -> None:
        self.conn_btn.config(state=tk.NORMAL)
        self._last_display = float("-inf")
        key = "state_" + state
        self._status_key = key
        self.status_line.config(text=t(self.settings.language, key))
        tone = {
            STATE_OK: "ok",
            STATE_FAILED: "warn",
            STATE_EXPIRED: "err",
        }.get(state, "neutral")
        self._set_status_tone(tone)

    def test_notification(self) -> None:
        lang = self.settings.language

        def worker() -> None:
            ok = self.ws.send_notification(t(lang, "button_notify_test"))

            def apply() -> None:
                key = "xsoverlay_running" if ok else "xsoverlay_stopped"
                self._status_key = key
                self.status_line.config(text=t(self.settings.language, key))
                self._set_status_tone("ok" if ok else "warn")

            self._post(apply)

        threading.Thread(target=worker, daemon=True).start()

    def open_settings(self) -> None:
        """検証済みIPの本体設定画面（機器ルートページ）を開く。/ota は使わない。"""
        lang = self.settings.language
        with self._snap_lock:
            snap = self._snapshot
            pending = getattr(self, "_target_pending", False)
        ip = snap.verified_ip if snap else None
        if pending or not is_lan_ip_literal(ip):
            self._status_key = "settings_no_verified"
            self.status_line.config(text=t(lang, "settings_no_verified"))
            self._set_status_tone("warn")
            return
        url = f"http://{ip}:{self.settings.device_port}/"
        if not webbrowser.open(url):
            self._status_key = "settings_no_verified"
            self.status_line.config(text=t(lang, "settings_no_verified"))
            self._set_status_tone("warn")

    def _open_fw_link(self, url: str) -> None:
        try:
            if webbrowser.open(url):
                return
        except (OSError, webbrowser.Error):
            pass
        self._status_key = "fw_link_error"
        self.status_line.config(text=t(self.settings.language, self._status_key))
        self._set_status_tone("warn")

    def save(self) -> None:
        lang = self.settings.language
        raw = self.threshold_var.get()  # StringVar に .value は無い。get() を使う（①）
        try:
            thresholds = tuple(int(x.strip()) for x in raw.split(","))
        except ValueError:
            self._status_key = "save_error"
            self.status_line.config(text=t(lang, "save_error"))  # 保存中断してエラー表示
            self._set_status_tone("err")
            return
        if not thresholds or any(v < 0 or v >= 100 for v in thresholds):
            self._status_key = "save_error"
            self.status_line.config(text=t(lang, "save_error"))
            self._set_status_tone("err")
            return
        host = self.host_var.get().strip()
        if host and parse_host(host) != host:
            self._status_key = "host_error"
            self.status_line.config(text=t(lang, "host_error"))
            self._set_status_tone("err")
            return
        old_host = self.settings.device_host
        raw_theme = self.theme_var.get() if hasattr(self, "theme_var") else self.settings.theme
        theme_value = raw_theme if isinstance(raw_theme, str) and raw_theme in VALID_THEMES else self.settings.theme
        raw_min = (
            self.auto_start_minimized_var.get()
            if hasattr(self, "auto_start_minimized_var")
            else self.settings.auto_start_minimized
        )
        auto_start_minimized = (
            raw_min if isinstance(raw_min, bool) else self.settings.auto_start_minimized
        )
        normalized_thresholds = sorted(set(thresholds), reverse=True)
        raw_openvr = (
            self.openvr_var.get()
            if hasattr(self, "openvr_var")
            else self.settings.openvr_driver_enabled
        )
        openvr_enabled = raw_openvr if isinstance(raw_openvr, bool) else self.settings.openvr_driver_enabled
        # GUIで変更していない設定項目（周期・検出・WS URL等）を保持する
        overrides = {
            **asdict(self.settings),
            "language": lang,
            "thresholds": thresholds,
            "device_host": host,
            "auto_start": self.auto_start_var.get(),
            "auto_start_minimized": auto_start_minimized,
            "openvr_driver_enabled": openvr_enabled,
            "theme": theme_value,
        }
        if normalized_thresholds != list(self.settings.thresholds):
            # 閾値変更時は再有効化値も既定値(25)を基準に再計算させ、過去の一時的な高閾値に引きずられないようにする
            overrides["reenable_at"] = Settings().reenable_at
        s = Settings(**overrides).validated()  # 不正値は既定へ正規化してから使用（①）
        try:
            save_settings(s)
        except (OSError, ValueError):
            self._status_key = "write_error"
            self.status_line.config(text=t(lang, "write_error"))
            self._set_status_tone("err")
            return
        previous = self.settings
        self.threshold_var.set(", ".join(map(str, s.thresholds)))
        from .auto_start import disable, enable, registered_here, registered_minimized

        if s.auto_start:
            registered = enable(minimized=True) if s.auto_start_minimized else enable()
        else:
            registered = disable()
        if not registered:
            # 自動起動の登録・解除に失敗した場合はレジストリ実態（または変更前設定）へ戻して保存し直す
            if getattr(sys, "frozen", False):
                s.auto_start = registered_here()
                s.auto_start_minimized = registered_minimized() if s.auto_start else previous.auto_start_minimized
            else:
                s.auto_start = previous.auto_start
                s.auto_start_minimized = previous.auto_start_minimized
            self.auto_start_var.set(s.auto_start)
            if hasattr(self, "auto_start_minimized_var"):
                self.auto_start_minimized_var.set(s.auto_start_minimized)
            if getattr(self, "_styled_ui", False) is True:
                self._sync_auto_start_minimized_state()
            try:
                save_settings(s)
            except (OSError, ValueError):
                pass
        self.settings = s
        changed = s.device_host != old_host
        if changed:
            self.settings_button.config(state=tk.DISABLED)

        def apply_settings():
            if changed:
                self.monitor.set_target(s.device_host)
                with self._snap_lock:
                    self._applied_generation = generation
            if changed or (s.thresholds, s.reenable_at) != (previous.thresholds, previous.reenable_at):
                with self._notifier_lock:
                    new = ThresholdNotifier(tuple(s.thresholds), s.reenable_at)
                    if not self.ws.connected:
                        new.pause()
                    self.monitor.notifier = self.notifier = new

        self.save_btn.config(state=tk.DISABLED)
        with self._snap_lock:
            if changed:
                self._requested_generation += 1
                self._target_pending = True
                self._snapshot = BatterySnapshot(None, None, None, STATE_UNSET)
            generation = self._requested_generation
            openvr_bridge = getattr(self, "openvr_bridge", None)
            if openvr_bridge is not None:
                openvr_bridge.set_enabled(
                    s.openvr_driver_enabled, self._snapshot, now_mono=self.monitor.clock_now()
                )
        if changed and getattr(self, "_styled_ui", False) is True:
            self._clear_target_display()
        self._commands.put(_PollerCommand("apply_settings", apply_settings))
        if hasattr(self, "wrist_label"):
            self._sync_wrist_labels(lang)
        if isinstance(getattr(self, "progress", None), BatteryGauge):
            with self._snap_lock:
                snap = self._snapshot
            self.progress.set_reading(
                snap.soc if snap else None,
                snap.state if snap else STATE_UNSET,
                s.thresholds,
            )
        if getattr(self, "_styled_ui", False) is True:
            self._thresholds_summary_label.config(
                text=_alerts_summary_text(lang, s.thresholds)
            )
        if not registered:
            status_key, tone = "startup_error", "warn"
        else:
            status_key, tone = "settings_saved", "ok"
        self._status_key = status_key
        self.status_line.config(text=t(lang, status_key))
        self._set_status_tone(tone)

    def _close_openvr_bridge(self) -> None:
        openvr_bridge = getattr(self, "openvr_bridge", None)
        if openvr_bridge is not None:
            openvr_bridge.mark_stopped(permanent=True)

    def _shutdown(self, *, withdraw_root: bool = False, tray=None) -> None:
        """タイマー・ポーラー・トレイ・イベント・Tk リソースを冪等に停止・解放する。"""
        if getattr(self, "_shutdown_done", False):
            return
        self._shutdown_done = True

        stop = getattr(self, "_stop", None)
        if stop is not None:
            stop.set()
        try:
            self._close_openvr_bridge()
        except Exception:
            pass
        commands = getattr(self, "_commands", None)
        if commands is not None:
            try:
                commands.put(_PollerCommand("stop"))
            except Exception:
                pass
        try:
            close_activate_signal()
        except Exception:
            pass

        root = getattr(self, "root", None)
        for timer_attr in ("_ui_tick_id", "_scroll_idle_id"):
            timer_id = getattr(self, timer_attr, None)
            if timer_id is not None and root is not None:
                try:
                    root.after_cancel(timer_id)
                except (AttributeError, tk.TclError):
                    pass
                setattr(self, timer_attr, None)

        poller = getattr(self, "_poller_thread", None)
        if poller is not None and poller.is_alive() and poller is not threading.current_thread():
            try:
                poller.join(timeout=1.0)
            except Exception:
                pass

        active_tray = tray if tray is not None else getattr(self, "_tray", None)
        self._tray = None
        if active_tray is not None:
            try:
                active_tray.stop()
            except Exception:
                pass

        self._window_icon_photo = None
        self._header_icon_photo = None
        monitor = getattr(self, "monitor", None)
        if monitor is not None and getattr(monitor, "on_target_change", None) == getattr(self, "_auto_target_changed", None):
            try:
                monitor.on_target_change = None
            except Exception:
                pass
        ws = getattr(self, "ws", None)
        if ws is not None and getattr(ws, "on_status", None) == getattr(self, "_on_ws_status", None):
            try:
                ws.on_status = None
            except Exception:
                pass
        for var_attr in (
            "threshold_var",
            "host_var",
            "auto_start_var",
            "auto_start_minimized_var",
            "openvr_var",
            "theme_var",
        ):
            if hasattr(self, var_attr):
                setattr(self, var_attr, None)
        if root is not None:
            if withdraw_root:
                try:
                    root.withdraw()
                except (AttributeError, tk.TclError):
                    pass
            try:
                root.destroy()
            except (AttributeError, tk.TclError):
                pass

    def destroy(self) -> None:
        """保留中のタイマーとワーカースレッドを停止し、ウィンドウを安全に破棄する。"""
        self._shutdown(withdraw_root=False)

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
        if getattr(self, "_start_minimized", False) and tray is None:
            # トレイが使えない場合は無表示常駐を避けて通常表示へ戻す
            self.root.deiconify()
        try:
            self.root.mainloop()
        finally:
            self._shutdown(withdraw_root=True, tray=tray)

    def _tray_image(self, soc: int | None):
        return render_tray_icon(soc)

    def _tray_title(self, lang: str, soc: int | None) -> str:
        title = t(lang, "app_title")
        if soc is None:
            return t(lang, "tray_tooltip_none", title=title)
        return t(lang, "tray_tooltip_soc", title=title, soc=soc)

    def _make_tray(self):
        if not _TRAY_AVAILABLE:
            return None

        def open_icon(icon):
            # pystrayスレッドからTkを直接触らない。メインスレッドが復元する（②）
            self._want_show.set()

        def quit_icon(icon):
            # root.after を別スレッドから呼ぶのはスレッド安全性違反。イベント経由で終了
            self._want_quit.set()

        lang = self.settings.language
        menu = pystray.Menu(
            pystray.MenuItem(lambda _item: t(self.settings.language, "tray_open"), open_icon, default=True),
            pystray.MenuItem(lambda _item: t(self.settings.language, "tray_quit"), quit_icon),
        )
        # Icon に渡すのは PIL.Image インスタンス（関数そのものを渡すと起動失敗。②）
        tray = pystray.Icon(
            "ftbatterylink", self._tray_image(None), self._tray_title(lang, None), menu
        )

        def setup(icon):
            try:
                icon.visible = True
            except Exception:
                if getattr(self, "_start_minimized", False):
                    self._want_show.set()
            else:
                if getattr(self, "_start_minimized", False) and not getattr(icon, "visible", False):
                    self._want_show.set()
            finally:
                self._tray_ready.set()

        tray.run_detached(setup=setup)
        self._tray = tray
        return tray
