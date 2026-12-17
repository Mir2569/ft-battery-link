import json

import pytest

from ft_battery_bridge import discovery


@pytest.fixture(autouse=True)
def local_dns(monkeypatch):
    monkeypatch.setattr(discovery, "resolve_lan_ip", lambda host: "192.168.0.7")


def test_parse_host_forms():
    assert discovery.parse_host("192.168.0.7") == "192.168.0.7"
    assert discovery.parse_host("192.168.0.7:8080") == "192.168.0.7"
    assert discovery.parse_host("http://192.168.0.7/face") == "192.168.0.7"
    assert discovery.parse_host("cam.local/path") == "cam.local"
    assert discovery.parse_host("") is None


def test_parse_host_rejects_strict():
    # 認証情報入りURL・範囲外ポート・Windowsデバイスパス・非httpスキームは拒否
    assert discovery.parse_host("http://user:pass@192.168.0.7/") is None
    assert discovery.parse_host("http://192.168.0.7:65536/") is None
    assert discovery.parse_host("http://192.168.0.7:0/") is None
    assert discovery.parse_host("https://192.168.0.7/") is None
    assert discovery.parse_host("C:\\camera\\device") is None
    assert discovery.parse_host("\\\\?\\usb#device") is None
    assert discovery.parse_host("192.168.0.7:abc") is None


def test_host_from_settings_url_face(tmp_path):
    # 実測形式 "http://<ip>/face" からホストのみ抽出
    f = tmp_path / "LocalSettings.json"
    f.write_text(
        json.dumps({"LastOpenedFaceCamera": "http://192.168.0.7/face", "OSCAddress": "127.0.0.1"}),
        encoding="utf-8",
    )
    assert discovery.host_from_settings(f) == "192.168.0.7"


def test_host_from_settings_empty_or_missing(tmp_path):
    f = tmp_path / "LocalSettings.json"
    f.write_text(json.dumps({"LastOpenedFaceCamera": ""}), encoding="utf-8")
    assert discovery.host_from_settings(f) is None
    f.write_text(json.dumps({"Other": 1}), encoding="utf-8")
    assert discovery.host_from_settings(f) is None
    missing = tmp_path / "no.json"
    assert discovery.host_from_settings(missing) is None


def test_host_from_settings_device_path_rejected(tmp_path):
    # USBカメラ名・Windowsデバイスパスは接続先として拒否（D05）
    f = tmp_path / "LocalSettings.json"
    f.write_text(json.dumps({"LastOpenedFaceCamera": "USB Camera 2"}), encoding="utf-8")
    assert discovery.host_from_settings(f) is None


def test_host_from_settings_ignores_other_keys(tmp_path):
    # 別設定内の ip/host は無視する（CANDIDATE_KEYS全体適用の危険回避）
    f = tmp_path / "LocalSettings.json"
    f.write_text(
        json.dumps({"OSCAddress": "10.0.0.5", "host": "10.0.0.6", "LastOpenedFaceCamera": "http://192.168.0.7/face"}),
        encoding="utf-8",
    )
    assert discovery.host_from_settings(f) == "192.168.0.7"


def test_detect_host_non_lan_rejected(tmp_path, monkeypatch):
    f = tmp_path / "LocalSettings.json"
    f.write_text(json.dumps({"LastOpenedFaceCamera": "http://8.8.8.8/face"}), encoding="utf-8")

    def fake_resolve(host):
        return None if host == "8.8.8.8" else "192.168.0.7"

    monkeypatch.setattr(discovery, "resolve_lan_ip", fake_resolve)
    assert discovery.detect_host(f) is None


def test_detect_host_lan_ok(tmp_path, monkeypatch):
    f = tmp_path / "LocalSettings.json"
    f.write_text(json.dumps({"LastOpenedFaceCamera": "http://192.168.0.7/face"}), encoding="utf-8")
    monkeypatch.setattr(discovery, "resolve_lan_ip", lambda host: "192.168.0.7")
    assert discovery.detect_host(f) == "192.168.0.7"


def test_broken_json_no_crash(tmp_path):
    f = tmp_path / "LocalSettings.json"
    f.write_text('{"LastOpenedFaceCamera": "http://192.168.0.7/face"', encoding="utf-8")  # 書き込み途中
    assert discovery.detect_host(f) is None
