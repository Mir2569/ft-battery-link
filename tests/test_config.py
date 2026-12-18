import json

from ft_battery_bridge.config import Settings, load_settings, save_settings


def test_roundtrip(tmp_path):
    p = tmp_path / "settings.json"
    s = Settings(language="en", device_host="192.168.0.7", thresholds=[30, 15, 8], fw_auto_check=True)
    save_settings(s, p)
    loaded = load_settings(p)
    assert loaded.language == "en"
    assert loaded.device_host == "192.168.0.7"
    # validated() が重複排除・昇順に正規化する（保存値は正準形になる）
    assert loaded.thresholds == [30, 15, 8]
    assert loaded.fw_auto_check is True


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


def test_local_http_enabled_default_and_validation(tmp_path):
    assert Settings().local_http_enabled is False
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"local_http_enabled": "yes"}), encoding="utf-8")
    assert load_settings(p).local_http_enabled is False
    p.write_text(json.dumps({"local_http_enabled": True}), encoding="utf-8")
    assert load_settings(p).local_http_enabled is True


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
