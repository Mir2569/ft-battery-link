import json
import queue
import sys
import threading
from unittest.mock import MagicMock, Mock

import pytest

from ft_battery_bridge import __main__ as entry, auto_start, config, discovery, gui, state
from ft_battery_bridge.engine import BatteryMonitor, BatterySnapshot, STATE_EXPIRED, STATE_FAILED
from ft_battery_bridge.fetch import FetchError, fetch_prefix
from ft_battery_bridge.mdns import mdns_full_name
from ft_battery_bridge.notify import SettingsNameNotifier, ThresholdNotifier
from ft_battery_bridge.soc import extract
from ft_battery_bridge.xsoverlay import XSOverlayClient


@pytest.mark.parametrize("value", ["99.5", "-2", "50abc", "９９", "20_"])
def test_invalid_soc(value):
    assert extract(f"window.__SOC={value};".encode())[0] is None


def test_host_switch_and_forced_read():
    pages = iter([(b"window.__SOC=12;", "10.0.0.2"), b"", b"", b""])
    monitor = BatteryMonitor(host="camera.local", fetch_fn=lambda *_: next(pages), clock=lambda: 1)
    first = monitor.tick(0)
    assert first.verified_ip == "10.0.0.2"
    failed = monitor.test_fetch_now()
    assert failed.state == STATE_FAILED and failed.success_wall == first.success_wall
    assert monitor.tick(80).state == STATE_EXPIRED
    monitor.set_target("other.local")
    last = monitor.tick(81)
    assert last.verified_ip is last.soc is last.last_success is None


@pytest.mark.parametrize("bad", ["8.8.8.8", "10.0.0.1@host", "127.0.0.1", 42])
def test_state_and_open_guard(bad, monkeypatch, tmp_path):
    path = tmp_path / "state.json"
    state.save_verified_ip("10.0.0.1", path)
    assert state.load_verified_ip(path) == "10.0.0.1"
    path.write_text(json.dumps({"verified_ip": bad}), encoding="utf-8")
    assert state.load_verified_ip(path) is None
    app = MagicMock(_target_pending=False)
    app._snapshot.verified_ip = bad
    launch = Mock()
    monkeypatch.setattr(gui.webbrowser, "open", launch)
    gui.App.open_settings(app)
    launch.assert_not_called()


def test_inputs(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    path.write_text('{"thresholds":true,"device_port":true,"xsoverlay_ws_url":"ws://remote"}',
                    encoding="utf-8")
    assert config.load_settings(path) == config.Settings()
    s = config.Settings(thresholds=[5, 5, 30, True, 100]).validated()
    assert s.thresholds == [30, 5] and s.reenable_at == 31
    with pytest.raises(FetchError):
        fetch_prefix("camera", True)
    with pytest.raises(ValueError):
        XSOverlayClient("ws://remote")
    assert mdns_full_name("cam.local.") == "cam.local"
    assert not mdns_full_name("bad..name")
    for bad in ("Z:/test", "http://@cam/", "cam..local", "cam:²"):
        assert discovery.parse_host(bad) is None
    path.write_text(r'{"LastOpenedFaceCamera":"http:\/\/10.0.0.2\/face"}', encoding="utf-8")
    monkeypatch.setattr(discovery, "resolve_lan_ip", lambda value: value)
    assert discovery.host_from_settings(path) == "10.0.0.2"
    monkeypatch.setattr(discovery, "MAX_SETTINGS_BYTES", 10)
    assert discovery.host_from_settings(path) is None


def test_retry_and_confirm():
    n = SettingsNameNotifier()
    assert not n.on_sample(None, None)
    assert not n.on_sample("1", "cam")
    assert n.on_sample("2", "")
    n.cancel_alert()
    assert n.on_sample("2", "")
    n.confirm_alert()
    assert not n.on_sample("2", "")
    n.reset()
    assert not n.on_sample("3", None)
    low = ThresholdNotifier()
    assert low.on_sample(9) == 10
    low.rollback()
    assert low.on_sample(9) == 10
    low.confirm()
    assert low.on_sample(9) is None


def test_gui_save(monkeypatch):
    app = MagicMock(settings=config.Settings(device_port=8000), _commands=queue.Queue(), local_http=None)
    app.ws.connected = False
    app.host_var.get.return_value = "camera.local"
    app.auto_start_var.get.return_value = False
    app.fw_auto_var.get.return_value = False
    app.local_http_var.get.return_value = False
    monkeypatch.setattr(auto_start, "disable", lambda: False)
    for bad in ("", "x", "100", "2,,5", "-1"):
        app.threshold_var.get.return_value = bad
        gui.App.save(app)
        assert not config.settings_path().exists()
    app.threshold_var.get.return_value = "15,5"
    gui.App.save(app)
    app._commands.get_nowait()()
    assert app.monitor.notifier is app.notifier and app.notifier.paused
    assert config.load_settings().device_port == 8000
    app.monitor.set_target.assert_called_once_with("camera.local")
    app.status_line.config.assert_called_with(text=gui.t("ja", "startup_error"))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows")
def test_tray(monkeypatch):
    app = gui.App.__new__(gui.App)
    app.root = Mock()
    app.settings = config.Settings()
    app._want_show = threading.Event()
    app._want_quit = threading.Event()
    app._tray_ready = threading.Event()
    icon = Mock()
    monkeypatch.setattr(gui.pystray, "Icon", icon)
    tray = app._make_tray()
    tray.run_detached.call_args.kwargs["setup"](tray)
    assert isinstance(icon.call_args.args[1], gui.Image.Image)
    img100 = app._tray_image(100)
    img_none = app._tray_image(None)
    assert img100.size == (64, 64) and img100.mode == "RGBA"
    # soc=100 でも顔領域（上部）やバッテリー上枠外に充填色の緑がはみ出さない
    assert img100.getpixel((32, 14))[1] < 60
    assert img100.getpixel((30, 43)) != img_none.getpixel((30, 43))
    app._hide_to_tray()
    app.root.withdraw.assert_called_once()
    for item in icon.call_args.args[3].items:
        item(tray)
    assert app._want_show.is_set() and app._want_quit.is_set()
    app._ui_events = queue.Queue()
    app._ui_tick()
    app.root.deiconify.assert_called_once()
    app.root.quit.assert_called_once()


def test_preview(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["app", "--preview"])
    for key in ("load_settings", "load_verified_ip", "default_settings_path"):
        monkeypatch.setattr(entry, key, Mock(side_effect=AssertionError))
    app, ws = Mock(), Mock()
    monkeypatch.setattr(entry, "App", app)
    monkeypatch.setattr(entry, "XSOverlayClient", ws)
    assert entry._run() == 0
    assert app.call_args.args[1].tick().state == "unset"
    app.return_value.save_btn.config.assert_called_with(state="disabled")
    ws.return_value.start.assert_not_called()


def test_startup(monkeypatch):
    registry = MagicMock()
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setattr(sys, "platform", "win32")
    assert not auto_start.enable()
    assert auto_start.enable("X:/test app/app.exe")
    assert registry.SetValueEx.call_args.args[-1] == '"X:/test app/app.exe"'
    assert auto_start.disable()
    calls = Mock()
    for key in ("acquire", "release", "App", "XSOverlayClient"):
        monkeypatch.setattr(entry, key, getattr(calls, key))
    assert entry.main() == 0
    order = [c[0] for c in calls.mock_calls]
    assert order.index("App") < order.index("XSOverlayClient().start")
    assert order[-2:] == ["XSOverlayClient().stop", "release"]


def test_gui_retained_soc_preserved_on_language_toggle():
    app = gui.App.__new__(gui.App)
    app.settings = config.Settings(language="ja")
    for attr in (
        "root", "battery_label", "wrist_label", "thresholds_label", "device_host_label",
        "auto_start_cb", "fw_auto_cb", "conn_btn", "notify_btn", "fw_btn", "save_btn",
        "lang_button", "settings_button", "diag_header_label", "conn_label", "fw_current",
        "updated_label", "mdns_name_label", "mdns_resolve_label", "ip_match_label",
        "verified_ip_label", "diag_line_label", "ws_label", "local_http_cb", "local_http_label",
    ):
        setattr(app, attr, MagicMock())
    app.progress = {}
    app.ws = MagicMock(connected=False)
    app.local_http = None
    app._ui_events = queue.Queue()
    app._want_show = threading.Event()
    app._want_quit = threading.Event()
    app._snap_lock = threading.Lock()
    app._target_pending = False
    app._tray = None
    app._last_display = 0.0
    app._snapshot = BatterySnapshot(
        soc=88, version="1.0.4c", last_success=10.0, state=STATE_FAILED
    )
    app.toggle_language()
    app._ui_tick()
    assert app.progress["value"] == 88
    text = app.battery_label.config.call_args.kwargs["text"]
    assert "88%" in text and "1.0.4c" in text


def test_gui_save_reverts_auto_start_on_enable_failure(monkeypatch):
    app = MagicMock(settings=config.Settings(), _commands=queue.Queue(), local_http=None)
    app.ws.connected = False
    app.threshold_var.get.return_value = "20,10,5"
    app.host_var.get.return_value = ""
    app.auto_start_var.get.return_value = True
    app.fw_auto_var.get.return_value = False
    app.local_http_var.get.return_value = False
    monkeypatch.setattr(auto_start, "enable", lambda: False)
    gui.App.save(app)
    assert app.settings.auto_start is False
    app.auto_start_var.set.assert_called_with(False)
    assert config.load_settings().auto_start is False
    app.status_line.config.assert_called_with(text=gui.t("ja", "startup_error"))
