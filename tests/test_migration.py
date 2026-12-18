import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from ft_battery_link import __main__ as entry, migration, single_instance
from ft_battery_link.config import DEFAULT_XSOVERLAY_WS_URL, load_settings, settings_path
from ft_battery_link.state import state_path


@pytest.fixture
def old(tmp_path):
    root = tmp_path / "FTBatteryBridge"
    root.mkdir()
    return root


@pytest.mark.parametrize("url", [migration.LEGACY_URL, "ws://localhost:42070/?client=custom"])
def test_import_once(old, url):
    data = dict(language="en", theme="dark", auto_start=True, auto_start_minimized=True,
                xsoverlay_ws_url=url, thresholds=[20, 10, 10, -1], unknown=1)
    state = dict(verified_ip="192.168.1.42", verified_at="2026-01-02T03:04:05")
    for name, value in (("settings", data), ("state", state)):
        (old / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
    assert migration.migrate_legacy()
    settings = load_settings()
    assert settings_path().parent.name == "FTBatteryLink"
    assert settings.theme == "dark" and settings.language == "en"
    assert settings.thresholds == [20, 10]
    assert not settings.auto_start and settings.auto_start_minimized
    assert settings.xsoverlay_ws_url == (DEFAULT_XSOVERLAY_WS_URL if url == migration.LEGACY_URL else url)
    assert json.loads(state_path().read_text(encoding="utf-8")) == state
    assert json.loads((old / "settings.json").read_text(encoding="utf-8")) == data
    settings_path().unlink()
    state_path().unlink()
    assert migration.migrate_legacy()
    assert not settings_path().exists() and not state_path().exists()


@pytest.mark.parametrize("invalid", [b"[]", b"\xff", b'{"verified_ip":"8.8.8.8"}',
                                     b'{"verified_ip":"10.0.0.2","verified_at":"bad"}'])
def test_retry_keeps_existing_data(old, invalid):
    (old / "state.json").write_bytes(invalid)
    (old / "settings.json").write_bytes(b'{"language":"en"}')
    assert not migration.migrate_legacy()
    assert load_settings().language == "en" and not state_path().exists()
    settings_path().write_bytes(b"{}")
    (old / "state.json").write_bytes(b'{"verified_ip":"10.0.0.2"}')
    assert migration.migrate_legacy()
    assert settings_path().read_bytes() == b"{}" and state_path().exists()


def test_write_failure_and_missing_state(old, monkeypatch):
    source = old / "settings.json"
    source.write_bytes(b"invalid")
    assert not migration.migrate_legacy()
    source.write_bytes(b"{}")
    with monkeypatch.context() as m:
        m.setattr(Path, "rename", MagicMock(side_effect=PermissionError))
        assert not migration.migrate_legacy()
        assert not settings_path().exists()
    assert migration.migrate_legacy()
    assert settings_path().exists() and not state_path().exists()


def test_preview_skips_import(old, monkeypatch):
    (old / "settings.json").write_bytes(b"{}")
    monkeypatch.setattr(sys, "argv", ["link", "--preview"])
    for name in ("App", "XSOverlayClient", "LocalBatteryServer", "BatteryMonitor"):
        monkeypatch.setattr(entry, name, MagicMock())
    assert entry._run() == 0
    assert not settings_path().parent.exists()


@pytest.mark.parametrize("registered", [False, True])
def test_minimized_requires_new_registration(old, monkeypatch, registered):
    (old / "settings.json").write_bytes(b'{"auto_start_minimized":true,"auto_start":true}')
    startup = MagicMock()
    startup.registered_here.return_value = registered
    startup.registered_minimized.return_value = False
    monkeypatch.setattr(migration, "auto_start", startup)
    assert migration.migrate_legacy()
    assert startup.enable.call_count == int(registered)
    if registered:
        startup.enable.assert_called_once_with(minimized=True)
    startup.disable.assert_not_called()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows の名前付き Mutex")
def test_legacy_mutex(monkeypatch):
    import ctypes
    api = MagicMock()
    monkeypatch.setattr(single_instance, "_kernel32", lambda: api)
    monkeypatch.setattr(ctypes, "get_last_error", MagicMock(side_effect=[0, 183, 0, 0]))
    monkeypatch.setattr(single_instance, "_mutex_handles", [])
    monkeypatch.setattr(single_instance, "_activate_event", None)
    api.CreateMutexW.side_effect = [1, 2, 3, 4]
    try:
        assert not single_instance.acquire()
        assert [c.args[0] for c in api.CloseHandle.call_args_list] == [1, 2]
        assert single_instance.acquire()
        single_instance.release()
        assert [c.args[2] for c in api.CreateMutexW.call_args_list] == [
            "FTBatteryLink.SingleInstance", "FTBatteryBridge.SingleInstance"] * 2
        assert api.CloseHandle.call_count == 4
    finally:
        single_instance._mutex_handles.clear()
