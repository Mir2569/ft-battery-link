import gc
from pathlib import Path
import sys
import tkinter as tk
from tkinter import font as tkfont
from unittest.mock import MagicMock

from PIL import Image
import pytest

from ft_battery_link import config, gui, icons
from ft_battery_link.engine import BatterySnapshot, STATE_FAILED, STATE_OK
from ft_battery_link.fw import FwResult, STATE_CANNOT_VERIFY
from ft_battery_link.i18n import t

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


def test_load_app_icon_png_and_base64(tmp_path):
    png_path = icons.asset_path("app_icon.png")
    expected_bytes = png_path.read_bytes()
    assert icons.load_app_icon_png() == expected_bytes
    b64 = icons.load_app_icon_base64()
    assert isinstance(b64, str)
    assert not b64.startswith("data:")
    assert "\n" not in b64 and "\r" not in b64
    import base64

    assert base64.b64decode(b64) == expected_bytes

    missing = tmp_path / "missing.png"
    assert icons.load_app_icon_png(missing) is None
    assert icons.load_app_icon_base64(missing) is None

    invalid = tmp_path / "bad.png"
    invalid.write_bytes(b"not a png")
    assert icons.load_app_icon_png(invalid) is None
    assert icons.load_app_icon_base64(invalid) is None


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

    spec_text = (ROOT / "ft-battery-link.spec").read_text(encoding="utf-8")
    assert "('src/ft_battery_link/assets', 'ft_battery_link/assets')" in spec_text
    assert "icon='src/ft_battery_link/assets/app_icon.ico'" in spec_text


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


def test_battery_gauge_high_dpi_no_overlap():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    try:
        root.withdraw()
        for scale_factor in (1.0, 1.5, 2.0):
            root.tk.call("tk", "scaling", scale_factor * (96.0 / 72.0))
            gauge = gui.BatteryGauge(root, width=320)
            gauge.pack()
            gauge.set_reading(82, STATE_OK, (20, 10, 5))
            root.update_idletasks()
            root.update()

            canvas_h = int(float(gauge.cget("height")))
            markers = gauge.find_withtag("threshold_marker")
            labels = gauge.find_withtag("scale_label")
            assert len(markers) == 3
            assert len(labels) >= 2

            marker_boxes = [gauge.bbox(item) for item in markers]
            label_boxes = sorted((gauge.bbox(item) for item in labels), key=lambda b: b[0])
            assert all(b is not None for b in marker_boxes + label_boxes)

            max_marker_y1 = max(b[3] for b in marker_boxes)
            min_label_y0 = min(b[1] for b in label_boxes)
            max_label_y1 = max(b[3] for b in label_boxes)
            # 三角行と文字行が重ならず、すべての文字が Canvas 高さに収まること
            assert max_marker_y1 < min_label_y0
            assert max_label_y1 <= canvas_h

            # 横方向のラベル同士も重ならないこと
            for prev_box, next_box in zip(label_boxes, label_boxes[1:]):
                assert prev_box[2] < next_box[0]
            gauge.destroy()
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass
        gc.collect()


def test_real_gui_tabs_themes_language_and_preview(monkeypatch):
    monkeypatch.setattr(gui, "detect_system_theme", lambda: "light")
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
        assert app._window_icon_applied or app._window_icon_photo is not None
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

        # バックグラウンドポーラーの1秒後上書きレースを防いだ状態で失敗スナップショットを反映
        app._stop.set()
        app._commands.put(None)
        app._poller_thread.join(timeout=2.0)
        app._stop.clear()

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
        assert app._resolved_theme == "light"

        # 残量表示の更新確認（通常 → 保持中）
        app.progress["value"] = 45
        assert app.progress["value"] == 45
        app.progress.set_reading(15, STATE_FAILED, (20, 10, 5))
        assert app.progress["value"] == 15

        # 言語切替の確認（タブ名・テーマボタン・残量数値維持も含む）
        app._ui_tick()
        assert app.battery_label.cget("text") == "15%"
        app.toggle_language()
        assert app.settings.language == "en"
        assert app.fw_current.cget("text") == t("en", "fw_current") + ": 1.0.4c"
        assert app.fw_latest.cget("text") == t("en", "fw_latest") + ": -"
        assert app.fw_verified.cget("text") == t("en", "fw_verified_at") + ": -"
        assert app.root.title() == t("en", "app_title")
        assert app.battery_label.cget("text") == "15%"
        assert app._soc_sub_label.cget("text") == t("en", "battery_retained")
        app._ui_tick()
        assert app.battery_label.cget("text") == "15%"
        assert app._soc_sub_label.cget("text") == t("en", "battery_retained")
        assert app._hero_name_label.cget("text") == t("en", "device_short_name")
        assert app._tab_buttons[0].cget("text") == t("en", "tab_overview")
        assert app._tab_buttons[1].cget("text") == t("en", "tab_settings")
        assert app._theme_buttons["system"].cget("text") == t("en", "theme_system")
        assert app._theme_buttons["dark"].cget("text") == t("en", "theme_dark")
        assert app._theme_buttons["light"].cget("text") == t("en", "theme_light")

        # --preview と同様に操作ボタンの disabled 化が通ること
        for widget in (
            app.save_btn,
            app.auto_start_cb,
            app.auto_start_minimized_cb,
            app.local_http_cb,
            app.conn_btn,
            app.notify_btn,
        ):
            widget.config(state="disabled")
            assert widget.cget("state") == "disabled"

        # auto_start の ON/OFF と最小化起動チェックボックスの連動・言語切替
        app.auto_start_cb.config(state="normal")
        app.auto_start_var.set(False)
        app._sync_auto_start_minimized_state()
        assert str(app.auto_start_minimized_cb.cget("state")) == "disabled"
        app.auto_start_var.set(True)
        app._sync_auto_start_minimized_state()
        assert str(app.auto_start_minimized_cb.cget("state")) == "normal"
        app.auto_start_var.set(False)
        app._sync_auto_start_minimized_state()
        assert str(app.auto_start_minimized_cb.cget("state")) == "disabled"
        assert app.auto_start_minimized_cb.cget("text") == t("en", "auto_start_minimized")
        app.toggle_language()
        assert app.auto_start_minimized_cb.cget("text") == t("ja", "auto_start_minimized")
        app.toggle_language()
        assert app.auto_start_minimized_cb.cget("text") == t("en", "auto_start_minimized")

        # FW確認不可の理由が現在言語で表示され、言語切替で英語・日本語に追従すること
        fw_res = FwResult(
            STATE_CANNOT_VERIFY,
            "1.0.4c",
            reason="該当機器の登録なし",
            reason_code="fw_reason_no_entry",
        )
        app._apply_fw_result(fw_res)
        assert app.fw_latest.cget("text") == (
            f"{t('en', 'fw_cannot_verify')} ({t('en', 'fw_reason_no_entry')})"
        )
        app.toggle_language()  # en -> ja
        assert app.fw_latest.cget("text") == (
            f"{t('ja', 'fw_cannot_verify')} ({t('ja', 'fw_reason_no_entry')})"
        )
        app.toggle_language()  # ja -> en
        assert app.fw_latest.cget("text") == (
            f"{t('en', 'fw_cannot_verify')} ({t('en', 'fw_reason_no_entry')})"
        )
    finally:
        app.destroy()
        gc.collect()


def test_gui_restricted_work_area_scroll_and_save_error_visible(monkeypatch):
    def fake_work_area(root):
        scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        return int(round(760 * scale)), int(round(580 * scale))

    monkeypatch.setattr(gui, "_work_area_size", fake_work_area)
    monitor = MagicMock()
    monitor.notifier = MagicMock()
    monitor.settings_notifier = MagicMock()
    monitor.clock_now.return_value = 100.0
    monitor.tick.return_value = BatterySnapshot(soc=64, version="1.0.4c", last_success=100.0, state=STATE_OK)
    ws = MagicMock(connected=False)
    settings = config.Settings(language="ja", thresholds=[20, 10, 5], theme="dark")

    try:
        app = gui.App(settings, monitor, ws, local_http=None)
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    try:
        app.root.deiconify()
        app.root.update_idletasks()
        app.root.update()
        max_w, max_h = fake_work_area(app.root)
        win_w = app.root.winfo_width()
        win_h = app.root.winfo_height()
        assert win_w <= max_w and win_h <= max_h

        # タブ切替してもウィンドウサイズが変化しないこと
        app.select_tab(1)
        app.root.update_idletasks()
        app.root.update()
        assert (app.root.winfo_width(), app.root.winfo_height()) == (win_w, win_h)

        # 内容が収まらない狭い高さではスクロールバーが有効になること
        app._sync_scrollregion()
        app.root.update_idletasks()
        app.root.update()
        assert app._can_scroll is True
        assert app._scrollbar.winfo_manager() == "pack"
        assert app._scrollbar.winfo_ismapped()

        # 不正な閾値入力で保存エラーを出しても、保存ボタンとエラー行の両方が画面内に見えていること
        app.threshold_var.set("bad")
        app.save()
        app.root.update_idletasks()
        app.root.update()
        assert app.status_line.cget("text") == t("ja", "save_error")

        def assert_visible_inside_client(widgets):
            rx = app.root.winfo_rootx()
            ry = app.root.winfo_rooty()
            rw = app.root.winfo_width()
            rh = app.root.winfo_height()
            for w in widgets:
                assert w.winfo_ismapped()
                x0 = w.winfo_rootx() - rx
                y0 = w.winfo_rooty() - ry
                x1 = x0 + w.winfo_width()
                y1 = y0 + w.winfo_height()
                assert 0 <= x0 and x1 <= rw
                assert 0 <= y0 and y1 <= rh

        assert_visible_inside_client((app.save_btn, app.status_line))

        # 最小サイズ（minsize）まで縮小しても保存ボタン・エラー表示・本文操作領域と末尾スクロール到達が保たれること
        min_w, min_h = app.root.minsize()
        app.root.geometry(f"{min_w}x{min_h}")
        app.root.update_idletasks()
        app.root.update()
        app._sync_scrollregion()
        app.root.update_idletasks()
        app.root.update()
        assert_visible_inside_client((app.save_btn, app.status_line))
        assert app._scroll_canvas.winfo_height() >= 60

        app._scroll_canvas.yview_moveto(1.0)
        app.root.update_idletasks()
        app.root.update()
        c_y0 = app._scroll_canvas.winfo_rooty()
        c_y1 = c_y0 + app._scroll_canvas.winfo_height()
        last_btn = app._theme_buttons["light"]
        assert c_y0 <= last_btn.winfo_rooty() and last_btn.winfo_rooty() + last_btn.winfo_height() <= c_y1
    finally:
        app.destroy()
        gc.collect()


def test_real_gui_start_minimized_withdrawn_and_restore():
    if not gui._TRAY_AVAILABLE:
        pytest.skip("Tray backend unavailable")
    monitor = MagicMock()
    monitor.notifier = MagicMock()
    monitor.settings_notifier = MagicMock()
    monitor.clock_now.return_value = 100.0
    monitor.tick.return_value = BatterySnapshot(soc=70, version="1.0.4c", last_success=100.0, state=STATE_OK)
    ws = MagicMock(connected=False)
    settings = config.Settings(language="ja", auto_start=True, auto_start_minimized=True, theme="dark")

    try:
        app = gui.App(settings, monitor, ws, local_http=None, start_minimized=True)
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    try:
        assert app.root.state() == "withdrawn"
        assert app._save_bar.winfo_manager() == ""
        assert str(app.auto_start_minimized_cb.cget("state")) == "normal"

        app._want_show.set()
        app._ui_tick()
        app.root.update_idletasks()
        app.root.update()
        assert app.root.state() == "normal"
        assert app.root.winfo_width() >= 360 and app.root.winfo_height() >= 360
    finally:
        app.destroy()
        gc.collect()


def test_gui_high_dpi_200_restricted_work_area(monkeypatch):
    orig_tk = gui.tk.Tk

    def scaled_tk(*args, **kwargs):
        root = orig_tk(*args, **kwargs)
        root.tk.call("tk", "scaling", 2.0 * (96.0 / 72.0))
        return root

    monkeypatch.setattr(gui.tk, "Tk", scaled_tk)
    monkeypatch.setattr(gui, "_work_area_size", lambda _r: (1920, 1000))

    monitor = MagicMock()
    monitor.notifier = MagicMock()
    monitor.settings_notifier = MagicMock()
    monitor.clock_now.return_value = 100.0
    monitor.tick.return_value = BatterySnapshot(soc=64, version="1.0.4c", last_success=100.0, state=STATE_OK)
    ws = MagicMock(connected=False)
    settings = config.Settings(language="ja", thresholds=[20, 10, 5], theme="dark")

    try:
        app = gui.App(settings, monitor, ws, local_http=None)
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    try:
        app.root.deiconify()
        app.root.update_idletasks()
        app.root.update()
        win_w = app.root.winfo_width()
        win_h = app.root.winfo_height()
        min_w, min_h = app.root.minsize()
        assert win_w <= 1920 and win_h <= 1000
        assert min_w <= win_w and min_h <= win_h

        # 設定タブ切替後もウィンドウサイズが不変で、保存・エラー表示・本文領域・末尾到達が成立すること
        app.select_tab(1)
        app.threshold_var.set("bad")
        app.save()
        app.root.update_idletasks()
        app.root.update()
        assert (app.root.winfo_width(), app.root.winfo_height()) == (win_w, win_h)
        assert app.status_line.cget("text") == t("ja", "save_error")
        assert app._scroll_canvas.winfo_height() >= 80

        rx = app.root.winfo_rootx()
        ry = app.root.winfo_rooty()
        for w in (app.save_btn, app.status_line):
            assert w.winfo_ismapped()
            x0 = w.winfo_rootx() - rx
            y0 = w.winfo_rooty() - ry
            assert 0 <= x0 and x0 + w.winfo_width() <= win_w
            assert 0 <= y0 and y0 + w.winfo_height() <= win_h

        app._sync_scrollregion()
        app.root.update_idletasks()
        app.root.update()
        app._scroll_canvas.yview_moveto(1.0)
        app.root.update_idletasks()
        app.root.update()
        c_y0 = app._scroll_canvas.winfo_rooty()
        c_y1 = c_y0 + app._scroll_canvas.winfo_height()
        last_btn = app._theme_buttons["light"]
        assert c_y0 <= last_btn.winfo_rooty() and last_btn.winfo_rooty() + last_btn.winfo_height() <= c_y1
    finally:
        app.destroy()
        gc.collect()


def test_gui_stability_titlebar_gauge_zero_hover_i18n_and_http_conflict(monkeypatch):
    import ctypes
    import queue
    from ft_battery_link.engine import STATE_UNSET
    from ft_battery_link.local_http import HTTP_CONFLICT

    monitor = MagicMock()
    monitor.notifier = MagicMock()
    monitor.settings_notifier = MagicMock()
    monitor.clock_now.return_value = 100.0
    monitor.tick.return_value = BatterySnapshot(soc=None, version=None, last_success=None, state=STATE_UNSET)
    ws = MagicMock(connected=False)
    settings = config.Settings(language="ja", thresholds=[20, 10, 0], theme="dark")

    try:
        app = gui.App(settings, monitor, ws, local_http=None)
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    try:
        app.root.withdraw()

        # 1. BatteryGauge は 0% 閾値を受理する
        app.progress.set_reading(50, STATE_OK, (20, 10, 0))
        assert 0 in app.progress._thresholds

        # 2. 無効化中ボタンからの <Leave> でホバー色が通常色へ戻る
        normal_bg = app.save_btn.cget("bg")
        app._on_button_hover(app.save_btn, True, True)
        assert app.save_btn.cget("bg") != normal_bg
        app.save_btn.config(state=tk.DISABLED)
        app._on_button_hover(app.save_btn, True, False)
        assert app.save_btn.cget("bg") == normal_bg
        app.save_btn.config(state=tk.NORMAL)

        # 3. _ui_tick はコールバックやトレイ更新例外があっても停止せず再スケジュールする
        class _BrokenTray:
            visible = True
            title = ""

            @property
            def icon(self):
                return None

            @icon.setter
            def icon(self, _value):
                raise OSError("tray icon fail")

            def update_menu(self):
                raise OSError("menu fail")

        app._tray = _BrokenTray()
        with app._snap_lock:
            app._snapshot = BatterySnapshot(soc=60, version="1.0.4c", last_success=100.0, state=STATE_OK)
        app._ui_events.put(lambda: (_ for _ in ()).throw(RuntimeError("event boom")))
        app._ui_tick_id = None
        app._ui_tick()
        assert app._ui_tick_id is not None

        # 4. 言語切替で status_line、トレイメニュー(callable)、未取得時の動的ラベルが即時更新される
        app._status_key = "settings_saved"
        app.status_line.config(text=t("ja", "settings_saved"))
        with app._snap_lock:
            app._snapshot = None
        app.toggle_language()
        assert app.status_line.cget("text") == t("en", "settings_saved")
        assert app.ws_label.cget("text") == t("en", "xsoverlay_stopped")
        assert app.conn_label.cget("text") == t("en", "state_unset")

        # _make_tray のメニュー項目が現在言語に追従する
        if gui._TRAY_AVAILABLE:
            tray_mock = MagicMock()
            monkeypatch.setattr(gui.pystray, "Icon", tray_mock)
            app._make_tray()
            menu = tray_mock.call_args.args[3]
            assert menu.items[0].text == t("en", "tray_open")
            assert menu.items[1].text == t("en", "tray_quit")
            app.settings.language = "ja"
            assert menu.items[0].text == t("ja", "tray_open")
            assert menu.items[1].text == t("ja", "tray_quit")
            app._tray = None

        # 5. _apply_windows_titlebar_theme は ArgumentError を握りつぶしクラッシュしない
        bad_root = MagicMock()
        bad_root.winfo_id.return_value = 1 << 40
        fake_dwm = MagicMock()
        fake_dwm.DwmSetWindowAttribute.side_effect = ctypes.ArgumentError("overflow")
        monkeypatch.setattr(ctypes, "WinDLL", lambda *_a, **_k: fake_dwm)
        gui._apply_windows_titlebar_theme(bad_root, "dark")

        # 6. Local HTTP 競合時は status_line が local_http_conflict (warn) になる
        conflict_http = MagicMock()
        conflict_http.start.return_value = False
        conflict_http.status.return_value = HTTP_CONFLICT
        app.local_http = conflict_http
        app.local_http_var.set(True)
        app.auto_start_var.set(False)
        app._commands = queue.Queue()
        monkeypatch.setattr("ft_battery_link.auto_start.disable", lambda: True)
        app.save()
        assert app._status_key == "local_http_conflict"
        assert app._status_tone == "warn"
        assert app.status_line.cget("text") == t(app.settings.language, "local_http_conflict")
    finally:
        app.destroy()
        gc.collect()



def test_gui_poller_ws_status_fw_notify_test_notify_open_settings_save_and_hide(monkeypatch):
    import queue
    import threading

    app = gui.App.__new__(gui.App)
    app.root = MagicMock()
    app.settings = config.Settings(language="ja", device_port=8080)
    app.monitor = MagicMock()
    app.monitor.settings_notifier = MagicMock()
    app.notifier = MagicMock()
    app.ws = MagicMock(connected=True)
    app.local_http = None
    app._snap_lock = threading.Lock()
    app._notifier_lock = threading.Lock()
    app._fw_lock = threading.Lock()
    app._fw_pending = set()
    app._fw_notified = None
    app._snapshot = None
    app._commands = queue.Queue()
    app._ui_events = queue.Queue()
    app._stop = threading.Event()
    app._tray_ready = threading.Event()
    app._tray = None
    app._target_pending = False
    app._last_display = 0.0
    app._last_fw_result = None
    for attr in ("conn_btn", "save_btn", "status_line", "fw_current", "fw_latest", "fw_verified"):
        setattr(app, attr, MagicMock())

    # 1. _on_ws_status: False で pause、True で resume
    app._on_ws_status(False)
    app.notifier.pause.assert_called_once()
    app._on_ws_status(True)
    app.notifier.resume.assert_called_once()

    # 2. _poller: confirm/rollback、confirm_alert/cancel_alert、"test"、callable コマンド
    applied = []
    app.monitor.test_fetch_now.return_value = BatterySnapshot(
        soc=10, version="1.0.4c", last_success=1.0, state=STATE_OK,
        notification_level=10, settings_alert=True,
    )
    app.monitor.tick.side_effect = [
        BatterySnapshot(
            soc=5, version="1.0.4c", last_success=2.0, state=STATE_OK,
            notification_level=5, settings_alert=True,
        ),
        BatterySnapshot(soc=5, version="1.0.4c", last_success=3.0, state=STATE_OK),
    ]
    app.ws.send_notification.side_effect = [True, True, False, False]

    def stop_cmd():
        applied.append(True)
        app._stop.set()

    app._commands.put("test")
    app._commands.put(stop_cmd)
    app._poller()
    assert applied == [True]
    app.notifier.confirm.assert_called_once()
    app.notifier.rollback.assert_called_once()
    app.monitor.settings_notifier.confirm_alert.assert_called_once()
    app.monitor.settings_notifier.cancel_alert.assert_called_once()

    # キューに積まれた _show_test と _target_applied を実行
    app._target_pending = True
    while not app._ui_events.empty():
        app._ui_events.get_nowait()()
    assert app._target_pending is False
    app.conn_btn.config.assert_called_with(state=tk.NORMAL)
    app.save_btn.config.assert_called_with(state=tk.NORMAL)

    # 3. _fw_check_worker: newer=True で通知し、同一版の再チェックでは重複送信しない
    app.ws.send_notification.reset_mock()
    app.ws.send_notification.side_effect = None
    app.ws.send_notification.return_value = True
    fw_res = MagicMock(state=gui.STATE_VERIFIED, newer=True, latest="2.0.0", verified_at="2026-12-18")
    monkeypatch.setattr(gui, "check_firmware", lambda *a, **k: fw_res)
    app._ui_events = queue.Queue()
    app._fw_check_worker("1.0.4c", "ja")
    app._ui_events.get(timeout=2)()
    app._fw_check_worker("1.0.4c", "ja")
    app._ui_events.get(timeout=2)()
    app.ws.send_notification.assert_called_once()

    # 4. test_notification: 描画時点の言語で status_line を更新する
    app._ui_events = queue.Queue()
    app.test_notification()
    app.settings.language = "en"
    app._ui_events.get(timeout=2)()
    app.status_line.config.assert_called_with(text=t("en", "xsoverlay_running"))

    # 5. open_settings: LAN IP は http://ip:port/ を開き、_target_pending や失敗時は拒否/警告
    launched: list[str] = []
    monkeypatch.setattr(gui.webbrowser, "open", lambda url: launched.append(url) or True)
    app._snapshot = BatterySnapshot(soc=50, version="1.0.4c", last_success=1.0, state=STATE_OK, verified_ip="192.168.0.7")
    app._target_pending = False
    app.open_settings()
    assert launched == ["http://192.168.0.7:8080/"]

    app._target_pending = True
    app.open_settings()
    assert app._status_key == "settings_no_verified"

    app._target_pending = False
    monkeypatch.setattr(gui.webbrowser, "open", lambda url: False)
    app.open_settings()
    assert app._status_key == "settings_no_verified"

    # 6. save(): host_error と write_error 分岐
    app.threshold_var = MagicMock()
    app.threshold_var.get.return_value = "20, 10, 5"
    app.host_var = MagicMock()
    app.host_var.get.return_value = "http://user:pass@192.168.0.7"
    app.save()
    assert app._status_key == "host_error"

    app.host_var.get.return_value = "192.168.0.7"
    app.auto_start_var = MagicMock()
    app.auto_start_var.get.return_value = False
    app.fw_auto_var = MagicMock()
    app.fw_auto_var.get.return_value = False
    app.local_http_var = MagicMock()
    app.local_http_var.get.return_value = False
    monkeypatch.setattr(gui, "save_settings", MagicMock(side_effect=OSError("disk full")))
    app.save()
    assert app._status_key == "write_error"

    # 7. _hide_to_tray(): _tray_ready 未完了時はリトライし、トレイ不可時は root.quit()
    app._tray = MagicMock(visible=False)
    app._tray_ready.clear()
    app._hide_to_tray()
    app.root.after.assert_called_with(100, app._hide_to_tray)

    app._tray = None
    app._hide_to_tray()
    app.root.quit.assert_called_once()
