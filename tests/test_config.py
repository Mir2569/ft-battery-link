import json

from ft_battery_link.config import Settings, load_settings, save_settings


def test_roundtrip(tmp_path):
    p = tmp_path / "settings.json"
    s = Settings(language="en", device_host="192.168.0.7", thresholds=[30, 15, 8])
    save_settings(s, p)
    loaded = load_settings(p)
    assert loaded.language == "en"
    assert loaded.device_host == "192.168.0.7"
    # validated() が重複排除・降順に正規化する（保存値は正準形になる）
    assert loaded.thresholds == [30, 15, 8]


def test_legacy_firmware_settings_are_ignored(tmp_path):
    p = tmp_path / "settings.json"
    legacy = {"fw_auto_check": True, "fw_check_interval_hours": 1, "fw_registry_path": "old.json"}
    p.write_text(json.dumps({"language": "en", **legacy}), encoding="utf-8")
    settings = load_settings(p)
    assert settings.language == "en"
    save_settings(settings, p)
    assert legacy.keys().isdisjoint(json.loads(p.read_text(encoding="utf-8")))


def test_defaults_when_missing(tmp_path):
    loaded = load_settings(tmp_path / "nonexistent.json")
    assert loaded == Settings()


def test_validation_normalizes(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text(
        json.dumps({"language": "xx", "device_port": 99999, "thresholds": [], "expire_seconds": 1}),
        encoding="utf-8",
    )
    loaded = load_settings(p)
    assert loaded.language == "ja"
    assert loaded.device_port == 80
    assert loaded.thresholds == [20, 10, 5]
    assert loaded.expire_seconds == 75


def test_unknown_keys_ignored(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"language": "ja", "password": "secret!", "weird": 1}), encoding="utf-8")
    loaded = load_settings(p)
    assert loaded.language == "ja"
    assert not hasattr(loaded, "password")
    assert "password" not in json.dumps(loaded.__dict__)


def test_broken_json_falls_back(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text("{broken", encoding="utf-8")
    assert load_settings(p) == Settings()


def test_removed_http_key_is_ignored_and_not_saved(tmp_path):
    p = tmp_path / "settings.json"
    for value in (True, False, "yes", {"invalid": 1}):
        data = {"language": "en", "openvr_driver_enabled": False, "local_http_enabled": value}
        p.write_text(json.dumps(data), encoding="utf-8")
        settings = load_settings(p)
        assert settings == Settings(language="en", openvr_driver_enabled=False)
        save_settings(settings, p)
        assert "local_http_enabled" not in json.loads(p.read_text(encoding="utf-8"))
        assert load_settings(p) == settings


def test_removed_wrist_battery_key_is_ignored_and_not_saved(tmp_path):
    p = tmp_path / "settings.json"
    for value in (True, False, "yes", {"invalid": 1}):
        data = {"language": "en", "openvr_driver_enabled": False, "wrist_battery_display": value}
        p.write_text(json.dumps(data), encoding="utf-8")
        settings = load_settings(p)
        assert settings == Settings(language="en", openvr_driver_enabled=False)
        save_settings(settings, p)
        assert "wrist_battery_display" not in json.loads(p.read_text(encoding="utf-8"))
        assert load_settings(p) == settings


def test_theme_default_roundtrip_and_validation(tmp_path):
    assert Settings().theme == "system"
    p = tmp_path / "settings.json"
    for mode in ("dark", "light", "system"):
        save_settings(Settings(theme=mode), p)
        assert load_settings(p).theme == mode
    for bad in ("sepia", 123, True, None):
        p.write_text(json.dumps({"theme": bad}), encoding="utf-8")
        assert load_settings(p).theme == "system"


def test_auto_start_minimized_default_roundtrip_and_validation(tmp_path):
    assert Settings().auto_start_minimized is False
    p = tmp_path / "settings.json"
    save_settings(Settings(auto_start=True, auto_start_minimized=True), p)
    loaded = load_settings(p)
    assert loaded.auto_start is True
    assert loaded.auto_start_minimized is True
    for bad in ("yes", 1, None, []):
        p.write_text(json.dumps({"auto_start_minimized": bad}), encoding="utf-8")
        assert load_settings(p).auto_start_minimized is False


def test_bom_deep_nest_and_ws_url_hardening(tmp_path, monkeypatch):
    import queue
    from unittest.mock import MagicMock
    from ft_battery_link import auto_start, gui

    # utf-8-sig (BOM) の設定読込
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"language": "en"}), encoding="utf-8-sig")
    assert load_settings(p).language == "en"

    # 深いネスト JSON でも RecursionError で落ちない
    nested: object = 1
    for _ in range(900):
        nested = [nested]
    p.write_text(json.dumps({"device_host": nested}), encoding="utf-8")
    assert load_settings(p) == Settings()

    # _is_loopback_ws_url のフラグメント・制御文字拒否
    for bad_ws in (
        "ws://127.0.0.1:42070/#frag",
        "ws://localhost\r\n:42070/",
        " ws://localhost:42070/",
    ):
        assert Settings(xsoverlay_ws_url=bad_ws).validated().xsoverlay_ws_url == Settings().xsoverlay_ws_url

    # GUI で閾値を一時的に上げた後に戻すと reenable_at も 25 に復帰する
    app = MagicMock(settings=Settings(), _commands=queue.Queue())
    app.ws.connected = False
    app.host_var.get.return_value = ""
    app.auto_start_var.get.return_value = False
    monkeypatch.setattr(auto_start, "disable", lambda: True)

    app.threshold_var.get.return_value = "85, 20, 10"
    gui.App.save(app)
    assert app.settings.reenable_at == 86

    app.threshold_var.get.return_value = "20, 10, 5"
    gui.App.save(app)
    assert app.settings.thresholds == [20, 10, 5]
    assert app.settings.reenable_at == 25

    # 非 dict JSON は既定値へフォールバック、99閾値時は reenable_at=100 上限
    p.write_text("[]", encoding="utf-8")
    assert load_settings(p) == Settings()
    assert Settings(thresholds=[99]).validated().reenable_at == 100
