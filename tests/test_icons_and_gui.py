from pathlib import Path
import sys
import tkinter as tk
from tkinter import font as tkfont
from unittest.mock import MagicMock

from PIL import Image
import pytest

from ft_battery_bridge import config, gui, icons
from ft_battery_bridge.engine import BatterySnapshot, STATE_FAILED, STATE_OK
from ft_battery_bridge.i18n import t

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("size", [16, 32, 64, 256])
def test_render_app_icon_sizes(size):
    img = icons.render_app_icon(size)
    assert img.size == (size, size)
    assert img.mode == "RGBA"
    # 透明背景の角丸アイコンになっていること（縮小フィルタの微小にじみを許容）
    assert img.getpixel((0, 0))[3] <= 16


@pytest.mark.parametrize("soc", [None, 0, 15, 20, 21, 49, 50, 100, -5, 150])
def test_render_tray_icon_states_and_colors(soc):
    img = icons.render_tray_icon(soc, size=64)
    assert img.size == (64, 64)
    assert img.mode == "RGBA"
    if soc is not None and soc >= 50:
        # 緑系（G成分がRより大きい）
        center = img.getpixel((25, 43))
        assert center[1] > center[0]
    elif soc is not None and 21 <= soc <= 49:
        # 黄/アンバー系（R・Gが高くBが低い）
        center = img.getpixel((18, 43))
        assert center[0] > 180 and center[1] > 100 and center[2] < 60
    elif soc is not None and 1 <= soc <= 20:
        # 赤系（R成分がGより大きい）
        center = img.getpixel((15, 43))
        assert center[0] > center[1]
    # soc=100 でも顔領域・バッテリー上枠外に充填色の緑が漏れない
    if soc == 100:
        face_bg = img.getpixel((32, 14))
        assert face_bg[1] < 60
        top_border = img.getpixel((30, 33))
        assert top_border[0] > 180 and top_border[2] > 180


def test_icon_assets_and_spec_configured():
    ico_path = icons.asset_path("app_icon.ico")
    png_path = icons.asset_path("app_icon.png")
    assert ico_path.exists()
    assert png_path.exists()

    with Image.open(ico_path) as ico:
        sizes = ico.info.get("sizes", set())
        assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= set(sizes)

    with Image.open(png_path) as png:
        assert png.size == (256, 256)
        assert png.mode == "RGBA"

    spec_text = (ROOT / "ft-battery-bridge.spec").read_text(encoding="utf-8")
    assert "('src/ft_battery_bridge/assets', 'ft_battery_bridge/assets')" in spec_text
    assert "icon='src/ft_battery_bridge/assets/app_icon.ico'" in spec_text


def test_detect_and_resolve_system_theme(monkeypatch):
    assert gui.resolve_theme("dark") == "dark"
    assert gui.resolve_theme("light") == "light"

    if sys.platform != "win32":
        assert gui.detect_system_theme() == "dark"
        return

    class _FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    fake_winreg = MagicMock()
    fake_winreg.OpenKey.return_value = _FakeKey()
    fake_winreg.QueryValueEx.return_value = (1, 4)
    monkeypatch.setitem(sys.modules, "winreg", fake_winreg)
    assert gui.detect_system_theme() == "light"
    assert gui.resolve_theme("system") == "light"

    fake_winreg.QueryValueEx.return_value = (0, 4)
    assert gui.detect_system_theme() == "dark"

    fake_winreg.OpenKey.side_effect = OSError("missing")
    assert gui.detect_system_theme() == "dark"


def test_real_gui_tabs_themes_language_and_preview():
    monitor = MagicMock()
    monitor.notifier = MagicMock()
    monitor.settings_notifier = MagicMock()
    monitor.clock_now.return_value = 100.0
    monitor.tick.return_value = BatterySnapshot(
        soc=82,
        version="1.0.4c",
        last_success=100.0,
        state=STATE_OK,
        mdns_name="nareface",
        resolved_ip="10.0.0.8",
        verified_ip="10.0.0.8",
    )
    ws = MagicMock(connected=False)
    settings = config.Settings(language="ja", thresholds=[20, 10, 5], theme="dark")

    try:
        app = gui.App(settings, monitor, ws, local_http=None)
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    try:
        app.root.withdraw()
        assert isinstance(app.progress, gui.BatteryGauge)
        assert app._window_icon_photo is not None
        assert app.root.title() == t("ja", "app_title")

        # 開いている方のタブ見出しが閉じている方より大きく強調され、ウィンドウサイズが変わらないこと
        app.root.update()
        base_size = (app.root.winfo_width(), app.root.winfo_height())

        app.select_tab(0)
        app.root.update_idletasks()
        app.root.update()
        assert (app.root.winfo_width(), app.root.winfo_height()) == base_size
        f0 = tkfont.Font(font=app._tab_buttons[0].cget("font"))
        f1 = tkfont.Font(font=app._tab_buttons[1].cget("font"))
        assert f0.cget("size") > f1.cget("size")
        assert app._tab_buttons[0].winfo_reqheight() > app._tab_buttons[1].winfo_reqheight()

        app.select_tab(1)
        app.root.update_idletasks()
        app.root.update()
        assert (app.root.winfo_width(), app.root.winfo_height()) == base_size
        f0 = tkfont.Font(font=app._tab_buttons[0].cget("font"))
        f1 = tkfont.Font(font=app._tab_buttons[1].cget("font"))
        assert f1.cget("size") > f0.cget("size")
        assert app._tab_buttons[1].winfo_reqheight() > app._tab_buttons[0].winfo_reqheight()

        # 失敗時の長文スナップショット反映後もタブ切替でウィンドウサイズが変わらないこと
        with app._snap_lock:
            app._snapshot = BatterySnapshot(
                soc=15,
                version="1.0.4c",
                last_success=100.0,
                state=STATE_FAILED,
                mdns_name="nareface",
                resolved_ip=None,
                verified_ip="10.0.0.8",
            )
        app._last_display = float("-inf")
        app._ui_tick()
        app.select_tab(0)
        app.root.update_idletasks()
        app.root.update()
        assert (app.root.winfo_width(), app.root.winfo_height()) == base_size
        app.select_tab(1)
        app.root.update_idletasks()
        app.root.update()
        assert (app.root.winfo_width(), app.root.winfo_height()) == base_size

        # テーマ切替（ダーク / ライト / システム）
        app.set_theme_mode("light")
        assert app._resolved_theme == "light"
        assert app.root.cget("bg") == gui.PALETTES["light"]["window"]
        app.set_theme_mode("dark")
        assert app._resolved_theme == "dark"
        assert app.root.cget("bg") == gui.PALETTES["dark"]["window"]
        app.set_theme_mode("system")
        assert app.settings.theme == "system"
        assert app._resolved_theme in ("dark", "light")

        # 残量表示の更新確認（通常 → 保持中）
        app.progress["value"] = 45
        assert app.progress["value"] == 45
        app.progress.set_reading(15, STATE_FAILED, (20, 10, 5))
        assert app.progress["value"] == 15

        # 言語切替の確認（タブ名・テーマボタンも含む）
        app.toggle_language()
        assert app.settings.language == "en"
        assert app.root.title() == t("en", "app_title")
        assert app._tab_buttons[0].cget("text") == t("en", "tab_overview")
        assert app._tab_buttons[1].cget("text") == t("en", "tab_settings")
        assert app._theme_buttons["system"].cget("text") == t("en", "theme_system")
        assert app._theme_buttons["dark"].cget("text") == t("en", "theme_dark")
        assert app._theme_buttons["light"].cget("text") == t("en", "theme_light")

        # --preview と同様に操作ボタンの disabled 化が通ること
        for widget in (app.save_btn, app.auto_start_cb, app.local_http_cb, app.conn_btn, app.notify_btn):
            widget.config(state="disabled")
            assert widget.cget("state") == "disabled"
    finally:
        app._stop.set()
        try:
            app.root.destroy()
        except tk.TclError:
            pass
