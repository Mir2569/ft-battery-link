import json
import queue
import sys
import threading
from unittest.mock import MagicMock, Mock

import pytest

from ft_battery_link import __main__ as entry, auto_start, config, discovery, gui, state
from ft_battery_link.engine import BatteryMonitor, BatterySnapshot, STATE_EXPIRED, STATE_FAILED
from ft_battery_link.fetch import FetchError, fetch_prefix
from ft_battery_link.mdns import mdns_full_name
from ft_battery_link.notify import SettingsNameNotifier, ThresholdNotifier
from ft_battery_link.soc import extract
from ft_battery_link.xsoverlay import XSOverlayClient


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
    monkeypatch.setattr(sys, "argv", ["app"])
    registry = MagicMock()
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert not auto_start.enable()
    assert auto_start.enable("X:/test app/app.exe")
    assert registry.SetValueEx.call_args.args[-1] == '"X:/test app/app.exe"'
    assert auto_start.disable()

    # frozen=True の場合は DeleteValue が呼ばれることも確認
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    registry.QueryValueEx.return_value = (f'"{sys.executable}"', registry.REG_SZ)
    assert auto_start.disable()
    registry.DeleteValue.assert_called_once()
    monkeypatch.setattr(sys, "frozen", False, raising=False)

    calls = Mock()
    for key in ("acquire", "release", "App", "XSOverlayClient"):
        monkeypatch.setattr(entry, key, getattr(calls, key))
    assert entry.main() == 0
    order = [c[0] for c in calls.mock_calls]
    assert order.index("App") < order.index("XSOverlayClient().start")
    assert order[-2:] == ["XSOverlayClient().stop", "release"]


def test_main_entrypoint_branches_and_cleanup(monkeypatch, tmp_path):
    # 1. acquire() == False なら signal_existing() のみ呼び出して即終了
    with monkeypatch.context() as m:
        m.setattr(entry, "acquire", lambda: False)
        sig = MagicMock()
        run_mock = MagicMock()
        rel = MagicMock()
        m.setattr(entry, "signal_existing", sig)
        m.setattr(entry, "_run", run_mock)
        m.setattr(entry, "release", rel)
        assert entry.main() == 0
        sig.assert_called_once()
        run_mock.assert_not_called()
        rel.assert_not_called()

    # 2. _run(): notifier.pause() が ws.start() より前、local_http.start() 実行、app.run() 例外時も stop() 保証
    monkeypatch.setattr(sys, "argv", ["app"])
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    custom_cfg = tmp_path / "custom_baballonia.json"
    monkeypatch.setattr(
        entry,
        "load_settings",
        lambda: entry.Settings(
            local_http_enabled=True,
            use_baballonia_detection=True,
            baballonia_settings_path=str(custom_cfg),
        ),
    )
    order: list[str] = []
    notifier_mock = MagicMock()
    notifier_mock.pause.side_effect = lambda: order.append("notifier.pause")
    monkeypatch.setattr(entry, "ThresholdNotifier", lambda *a, **k: notifier_mock)
    ws_mock = MagicMock()
    ws_mock.start.side_effect = lambda: order.append("ws.start")
    ws_mock.stop.side_effect = lambda: order.append("ws.stop")
    monkeypatch.setattr(entry, "XSOverlayClient", lambda *a, **k: ws_mock)
    http_mock = MagicMock()
    http_mock.start.side_effect = lambda: order.append("http.start") or True
    http_mock.stop.side_effect = lambda: order.append("http.stop")
    monkeypatch.setattr(entry, "LocalBatteryServer", lambda *a, **k: http_mock)
    monitor_cls = MagicMock()
    monkeypatch.setattr(entry, "BatteryMonitor", monitor_cls)
    app_inst = MagicMock()
    app_inst.run.side_effect = RuntimeError("gui crash")
    monkeypatch.setattr(entry, "App", lambda *a, **k: app_inst)
    detect_seen: list[object] = []
    monkeypatch.setattr(entry, "detect_host", lambda p: detect_seen.append(p) or None)

    with pytest.raises(RuntimeError, match="gui crash"):
        entry._run()
    assert order[:3] == ["notifier.pause", "ws.start", "http.start"]
    assert order[-2:] == ["http.stop", "ws.stop"]
    monitor_cls.call_args.kwargs["detect_fn"]()
    assert detect_seen == [custom_cfg]

    # 3. baballonia_settings_path 空時は default_settings_path() を使用
    monkeypatch.setattr(
        entry,
        "load_settings",
        lambda: entry.Settings(use_baballonia_detection=True, baballonia_settings_path=""),
    )
    default_p = tmp_path / "default_baballonia.json"
    monkeypatch.setattr(entry, "default_settings_path", lambda: default_p)
    app_inst.run.side_effect = None
    detect_seen.clear()
    assert entry._run() == 0
    monitor_cls.call_args.kwargs["detect_fn"]()
    assert detect_seen == [default_p]


@pytest.fixture
def language_app():
    app = gui.App.__new__(gui.App)
    app.settings = config.Settings(language="ja")
    for attr in (
        "root", "battery_label", "wrist_label", "thresholds_label", "device_host_label",
        "auto_start_cb", "fw_auto_cb", "conn_btn", "notify_btn", "fw_btn", "save_btn",
        "lang_button", "settings_button", "diag_header_label", "conn_label", "fw_current",
        "fw_latest", "fw_verified", "updated_label", "mdns_name_label", "mdns_resolve_label", "ip_match_label",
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
    app._last_fw_result = None
    return app


def test_gui_retained_soc_preserved_on_language_toggle(language_app):
    app = language_app
    app.toggle_language()
    app._ui_tick()
    assert app.progress["value"] == 88
    text = app.battery_label.config.call_args.kwargs["text"]
    assert "88%" in text and "1.0.4c" in text


@pytest.mark.parametrize("has_snapshot", [False, True])
def test_fw_labels_before_first_check(language_app, has_snapshot):
    app = language_app
    if not has_snapshot:
        app._snapshot = None
    app._fw_check_worker = MagicMock()
    for lang in ("en", "ja"):
        app.toggle_language()
        current = "1.0.4c" if has_snapshot else "-"
        assert app.fw_current.config.call_args.kwargs["text"] == gui.t(lang, "fw_current") + ": " + current
        assert app.fw_latest.config.call_args.kwargs["text"] == gui.t(lang, "fw_latest") + ": -"
        assert app.fw_verified.config.call_args.kwargs["text"] == gui.t(lang, "fw_verified_at") + ": -"
    app._fw_check_worker.assert_not_called()


def test_fw_result_uses_language_when_rendered(language_app, monkeypatch):
    app = language_app
    result = Mock(state=gui.STATE_VERIFIED, newer=False, latest="1.0.4c", verified_at="2026-01-02")
    check = MagicMock(return_value=result)
    monkeypatch.setattr(gui, "check_firmware", check)
    app.fw_check()
    render = app._ui_events.get(timeout=3)
    app.toggle_language()
    render()
    for lang in ("en", "ja"):
        if lang == "ja":
            app.toggle_language()
        assert app.fw_latest.config.call_args.kwargs["text"] == gui.t(lang, "fw_latest") + ": 1.0.4c"
        assert app.fw_verified.config.call_args.kwargs["text"] == gui.t(lang, "fw_verified_at") + ": 2026-01-02"
    check.assert_called_once()
    app.ws.send_notification.assert_not_called()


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


def test_auto_start_minimized_cli_and_registration(monkeypatch):
    registry = MagicMock()
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setattr(sys, "platform", "win32")
    assert auto_start.enable("X:/test app/app.exe", minimized=True)
    assert registry.SetValueEx.call_args.args[-1] == '"X:/test app/app.exe" --minimized'

    for argv, expected_minimized in (
        (["app", "--minimized"], True),
        (["app", "--preview", "--minimized"], False),
    ):
        monkeypatch.setattr(sys, "argv", argv)
        monkeypatch.setattr(sys, "frozen", False, raising=False)
        monkeypatch.setattr(entry, "load_settings", lambda: entry.Settings(use_baballonia_detection=False))
        app_mock, ws_mock = Mock(), Mock()
        monkeypatch.setattr(entry, "App", app_mock)
        monkeypatch.setattr(entry, "XSOverlayClient", ws_mock)
        monkeypatch.setattr(entry, "LocalBatteryServer", Mock())
        monkeypatch.setattr(entry, "BatteryMonitor", Mock())
        assert entry._run() == 0
        assert app_mock.call_args.kwargs["start_minimized"] is expected_minimized


def test_gui_save_auto_start_minimized_and_rollback(monkeypatch):
    calls = []

    def fake_enable(*, minimized=False):
        calls.append(minimized)
        return True

    app = MagicMock(settings=config.Settings(), _commands=queue.Queue(), local_http=None)
    app.ws.connected = False
    app.threshold_var.get.return_value = "20,10,5"
    app.host_var.get.return_value = ""
    app.auto_start_var.get.return_value = True
    app.auto_start_minimized_var.get.return_value = True
    app.fw_auto_var.get.return_value = False
    app.local_http_var.get.return_value = False
    monkeypatch.setattr(auto_start, "enable", fake_enable)
    gui.App.save(app)
    assert calls == [True]
    assert app.settings.auto_start is True
    assert app.settings.auto_start_minimized is True
    loaded = config.load_settings()
    assert loaded.auto_start is True and loaded.auto_start_minimized is True

    monkeypatch.setattr(auto_start, "enable", lambda *, minimized=False: False)
    app.settings = config.Settings()
    gui.App.save(app)
    assert app.settings.auto_start is False
    app.auto_start_var.set.assert_called_with(False)
    app.status_line.config.assert_called_with(text=gui.t("ja", "startup_error"))

    # 既に自動起動が有効な状態で --minimized 有効化に失敗した場合、auto_start は維持して minimized のみ戻す
    app.settings = config.Settings(auto_start=True, auto_start_minimized=False)
    app.auto_start_var.get.return_value = True
    app.auto_start_minimized_var.get.return_value = True
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    gui.App.save(app)
    assert app.settings.auto_start is True
    assert app.settings.auto_start_minimized is False

    # disable() 失敗時は auto_start=True へ戻す
    app.settings = config.Settings(auto_start=True, auto_start_minimized=True)
    app.auto_start_var.get.return_value = False
    app.auto_start_minimized_var.get.return_value = False
    monkeypatch.setattr(auto_start, "disable", lambda: False)
    gui.App.save(app)
    assert app.settings.auto_start is True
    assert app.settings.auto_start_minimized is True


def test_start_minimized_falls_back_when_tray_unavailable(monkeypatch):
    app = gui.App.__new__(gui.App)
    app.root = Mock()
    app.settings = config.Settings()
    app.local_http = None
    app._stop = threading.Event()
    app._commands = queue.Queue()
    app._ui_tick_id = None
    app._scroll_idle_id = None
    app._want_show = threading.Event()
    app._want_quit = threading.Event()
    app._tray_ready = threading.Event()
    app._start_minimized = True
    app._make_tray = Mock(return_value=None)
    app.run()
    app.root.deiconify.assert_called_once()

    if sys.platform == "win32":
        class _SilentFailIcon:
            def __init__(self, *args, **kwargs):
                self._visible = False
                self.setup_fn = None

            @property
            def visible(self):
                return self._visible

            @visible.setter
            def visible(self, value):
                # 通知アイコン登録失敗などで visible=True にならないケースを模擬
                self._visible = False

            def run_detached(self, setup):
                self.setup_fn = setup

        app2 = gui.App.__new__(gui.App)
        app2.root = Mock()
        app2.settings = config.Settings()
        app2._want_show = threading.Event()
        app2._want_quit = threading.Event()
        app2._tray_ready = threading.Event()
        app2._start_minimized = True
        monkeypatch.setattr(gui.pystray, "Icon", _SilentFailIcon)
        tray = app2._make_tray()
        tray.setup_fn(tray)
        assert app2._tray_ready.is_set()
        assert app2._want_show.is_set()

        class _RaisingIcon(_SilentFailIcon):
            @property
            def visible(self):
                return False

            @visible.setter
            def visible(self, value):
                raise OSError("tray unavailable")

        app3 = gui.App.__new__(gui.App)
        app3.root = Mock()
        app3.settings = config.Settings()
        app3._want_show = threading.Event()
        app3._want_quit = threading.Event()
        app3._tray_ready = threading.Event()
        app3._start_minimized = True
        monkeypatch.setattr(gui.pystray, "Icon", _RaisingIcon)
        tray3 = app3._make_tray()
        tray3.setup_fn(tray3)
        assert app3._tray_ready.is_set()
        assert app3._want_show.is_set()
