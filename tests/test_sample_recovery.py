from ft_battery_bridge.config import Settings, load_settings
from ft_battery_bridge.engine import BatteryMonitor, STATE_FAILED, STATE_OK
from ft_battery_bridge.fetch import DEVICE_MARKER
from ft_battery_bridge.fw import STATE_CANNOT_VERIFY, check_firmware
from ft_battery_bridge.notify import ThresholdNotifier
from ft_battery_bridge.soc import PREFIX_BYTES, extract
from ft_battery_bridge.state import load_verified_ip


def test_save_error_does_not_stop_sampling_or_notifications():
    def deny_save(ip):
        raise PermissionError

    pages = iter([b"window.__SOC=19;", b"window.__SOC=9;"])
    notifier = ThresholdNotifier()
    monitor = BatteryMonitor(
        host="fake", fetch_fn=lambda *_: (next(pages), "10.0.0.1"),
        save_verified=deny_save, notifier=notifier,
    )
    first = monitor.tick(0)
    assert (first.state, first.soc, first.notification_level) == (STATE_OK, 19, 20)
    assert first.verified_ip == "10.0.0.1"
    notifier.confirm()
    second = monitor.tick(30)
    assert (second.state, second.soc, second.notification_level) == (STATE_OK, 9, 10)


def test_truncated_soc_does_not_trigger_notification():
    body = DEVICE_MARKER.ljust(242) + b"window.__SOC=99;"
    monitor = BatteryMonitor(
        host="fake", fetch_fn=lambda *_: body[:PREFIX_BYTES], notifier=ThresholdNotifier(),
    )
    snap = monitor.tick(0)
    assert (snap.state, snap.soc, snap.notification_level) == (STATE_FAILED, None, None)


def test_soc_boundary_uses_bytes_and_preserves_other_markers():
    head = '電池 window.__VER="1.0.4";window.__MDNS="demo";'.encode("utf-8")
    tail = b"window.__SOC=9"
    prefix = head.ljust(PREFIX_BYTES - len(tail)) + tail
    assert extract(prefix) == (None, "1.0.4", "demo")
    assert extract(head.ljust(PREFIX_BYTES - len(tail) - 1) + tail + b";")[0] == 9
    assert extract(tail)[0] == 9


def test_invalid_utf8_falls_back(tmp_path):
    path = tmp_path / "invalid.json"
    path.write_bytes(b"\xff")
    assert load_settings(path) == Settings()
    assert load_verified_ip(path) is None
    assert check_firmware(None, path).state == STATE_CANNOT_VERIFY
