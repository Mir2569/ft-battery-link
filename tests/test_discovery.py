import pytest

from ft_battery_bridge import discovery


def test_parse_host_forms():
    assert discovery.parse_host("192.168.0.7") == "192.168.0.7"
    assert discovery.parse_host("192.168.0.7:8080") == "192.168.0.7"
    assert discovery.parse_host("http://cam.local/") == "cam.local"
    assert discovery.parse_host("cam.local/path") == "cam.local"
    assert discovery.parse_host("") is None


def test_host_from_payload_variants():
    assert discovery.host_from_face_payload({"host": "192.168.0.7"}) == "192.168.0.7"
    assert discovery.host_from_face_payload({"ip": "http://192.168.0.7/"}) == "192.168.0.7"
    assert discovery.host_from_face_payload({"LastOpenedFaceCamera": "cam.local"}) == "cam.local"
    assert discovery.host_from_face_payload({"camera": {"ip": "192.168.0.9"}}) == "192.168.0.9"
    assert discovery.host_from_face_payload({"other": 1}) is None
    assert discovery.host_from_face_payload("192.168.0.7") == "192.168.0.7"


def test_detect_host_lan_ok(monkeypatch):
    monkeypatch.setattr(discovery, "get_face_json", lambda url, timeout=5.0: {"ip": "192.168.0.7"})
    monkeypatch.setattr(discovery, "resolve_is_lan", lambda h: True)
    assert discovery.detect_host("http://127.0.0.1:8090/face") == "192.168.0.7"


def test_detect_host_rejects_non_lan(monkeypatch):
    monkeypatch.setattr(discovery, "get_face_json", lambda url, timeout=5.0: {"ip": "8.8.8.8"})
    monkeypatch.setattr(discovery, "resolve_is_lan", lambda h: h == "127.0.0.1")
    assert discovery.detect_host("http://127.0.0.1:8090/face") is None


def test_detect_host_failure_fallback_none(monkeypatch):
    def boom(url, timeout=5.0):
        raise discovery.DiscoveryError("形式不明")
    monkeypatch.setattr(discovery, "get_face_json", boom)
    assert discovery.detect_host("http://127.0.0.1:8090/face") is None
