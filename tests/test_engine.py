from ft_battery_link.engine import (
    BatteryMonitor,
    IP_MATCH,
    IP_MISMATCH,
    IP_UNKNOWN,
    STATE_EXPIRED,
    STATE_FAILED,
    STATE_OK,
    STATE_UNSET,
)
from ft_battery_link.fetch import FetchError
from ft_battery_link.notify import SettingsNameNotifier, ThresholdNotifier


class FakeClock:
    def __init__(self, t0: float = 1000.0):
        self.t = t0

    def now(self) -> float:
        return self.t

    def advance(self, dt: float) -> float:
        self.t += dt
        return self.t


PAGE = b'<script>window.__SOC=99; window.__VER="1.0.4c"; http://nareface</script>'


def make_monitor(clock=None, fetch_fn=None, host="192.168.0.7", notifier=None, **kw):
    return BatteryMonitor(
        host=host,
        fetch_fn=fetch_fn or (lambda h, p: PAGE),
        clock=clock or FakeClock(),
        fetch_interval=kw.get("fetch_interval", 30),
        expire_seconds=kw.get("expire_seconds", 75),
        notifier=notifier,
        settings_notifier=kw.get("settings_notifier"),
        mdns_resolve=kw.get("mdns_resolve", lambda _: None),
        save_verified=kw.get("save_verified"),
        load_verified=kw.get("load_verified"),
    )


def test_fetch_interval_and_expiry():
    clock = FakeClock()
    calls = []
    def fetch_fn(h, p):
        calls.append(h)
        return PAGE
    m = make_monitor(clock=clock, fetch_fn=fetch_fn)
    snap = m.tick(clock.t)
    assert snap.state == STATE_OK and snap.soc == 99 and snap.version == "1.0.4c"
    assert len(calls) == 1

    clock.advance(29)
    m.tick(clock.t)
    assert len(calls) == 1  # 29秒では取得しない（30秒周期）

    clock.advance(1)
    m.tick(clock.t)
    assert len(calls) == 2  # 30秒で取得

    # 取得失敗後も最後の値は失効(75秒)まで保持
    def failing(h, p):
        raise FetchError("timeout")
    m._fetch_fn = failing  # 合成テストで取得関数を差し替え
    clock.advance(30)
    snap = m.tick(clock.t)
    assert snap.state == STATE_FAILED and snap.soc == 99

    clock.advance(46)  # 最終成功から76秒
    snap = m.tick(clock.t)
    assert snap.state == STATE_EXPIRED and snap.soc is None


def test_fetch_error_maps_to_failed():
    clock = FakeClock()
    def failing(h, p):
        raise FetchError("connection refused")
    m = make_monitor(clock=clock, fetch_fn=failing)
    snap = m.tick(clock.t)
    assert snap.state == STATE_FAILED and snap.error == "connection refused"


def test_unset_without_target():
    m = make_monitor(host="")
    snap = m.tick(1000.0)
    assert snap.state == STATE_UNSET


def test_notifier_level_in_snapshot():
    clock = FakeClock()
    notifier = ThresholdNotifier((20, 10, 5), 25)
    def fetch_soc(soc: int):
        return b"<script>window.__SOC=%d; http://nareface</script>" % soc
    values = iter([99, 20, 19])
    def fetch_fn(h, p):
        return fetch_soc(next(values))
    m = make_monitor(clock=clock, fetch_fn=fetch_fn, notifier=notifier)
    assert m.tick(clock.t).notification_level is None
    clock.advance(30)
    assert m.tick(clock.t).notification_level == 20
    clock.advance(30)
    assert m.tick(clock.t).notification_level is None


def test_mdns_states_reported_separately():
    clock = FakeClock()
    page = b'<script>window.__SOC=99; window.__MDNS="nareface.local"; http://nareface</script>'
    m = make_monitor(
        clock=clock,
        fetch_fn=lambda h, p: page,
        mdns_resolve=lambda name: "192.168.0.7",
    )
    snap = m.tick(clock.t)
    assert snap.mdns_name == "nareface.local"
    assert snap.resolved_ip == "192.168.0.7"
    assert snap.resolve_failed is False
    assert snap.ip_match == IP_MATCH


def test_mdns_resolve_failed_not_concluded_gone():
    clock = FakeClock()
    page = b'<script>window.__SOC=99; window.__MDNS="nareface.local"; http://nareface</script>'
    m = make_monitor(
        clock=clock,
        fetch_fn=lambda h, p: page,
        mdns_resolve=lambda name: None,
        host="192.168.0.7",
    )
    snap = m.tick(clock.t)
    assert snap.state == STATE_OK  # 解決失敗でも取得はOK（消失と断定しない）
    assert snap.mdns_name == "nareface.local"
    assert snap.resolved_ip is None
    assert snap.resolve_failed is True
    assert snap.ip_match == IP_UNKNOWN


def test_mdns_mismatch():
    clock = FakeClock()
    page = b'<script>window.__SOC=99; window.__MDNS="nareface.local"; http://nareface</script>'
    m = make_monitor(clock=clock, fetch_fn=lambda h, p: page, mdns_resolve=lambda name: "192.168.0.9")
    snap = m.tick(clock.t)
    assert snap.ip_match == IP_MISMATCH


def test_verified_ip_saved_and_fallback_on_resolve_failure():
    clock = FakeClock()
    saved: list[str] = []
    page = b'<script>window.__SOC=99; window.__MDNS="nareface.local"; http://nareface</script>'
    detected = iter(["192.168.0.7", None])  # 2周目の自動検出は失敗

    def resolve(name):
        return None  # mDNS失敗

    m = BatteryMonitor(
        host="",
        detect_fn=lambda: next(detected),
        fetch_fn=lambda h, p: page,
        clock=clock,
        mdns_resolve=resolve,
        save_verified=saved.append,
    )
    snap = m.tick(clock.t)
    assert snap.verified_ip == "192.168.0.7"
    assert saved == ["192.168.0.7"]  # 検証済みIPをローカル記憶（②）

    clock.advance(30)
    snap2 = m.tick(clock.t)
    # 自動・mDNS失敗時は保存IPへフォールバック（③）
    assert snap2.state == STATE_OK and snap2.verified_ip == "192.168.0.7"


def test_manual_host_respected_over_detection():
    clock = FakeClock()
    seen = []
    m = BatteryMonitor(
        host="192.168.0.5",
        detect_fn=lambda: "192.168.0.9",  # 自動検出結果は無視される
        fetch_fn=lambda h, p: seen.append(h) or PAGE,
        clock=clock,
    )
    m.tick(clock.t)
    assert seen == ["192.168.0.5"]


def test_load_verified_initial_state():
    m = BatteryMonitor(host="", detect_fn=lambda: None, load_verified=lambda: "192.168.0.3",
                       fetch_fn=lambda *_: b"window.__SOC=42;")
    snap = m.tick(1000.0)
    assert snap.verified_ip == "192.168.0.3"


def test_settings_alert_once_on_fw_change_with_name_change():
    clock = FakeClock()
    sn = SettingsNameNotifier()
    pages = [
        b'<script>window.__SOC=90; window.__VER="1.0.4c"; window.__MDNS="nareface.local"; http://nareface</script>',
        b'<script>window.__SOC=88; window.__VER="1.0.5"; window.__MDNS="renamed.local"; http://nareface</script>',
        b'<script>window.__SOC=87; window.__VER="1.0.5"; window.__MDNS="renamed.local"; http://nareface</script>',
    ]
    it = iter(pages)
    m = make_monitor(clock=clock, fetch_fn=lambda h, p: next(it), settings_notifier=sn)
    assert m.tick(clock.t).settings_alert is False  # 初回は基準記録のみ
    clock.advance(30)
    assert m.tick(clock.t).settings_alert is True  # FW変更+設定名変更 → 1回
    clock.advance(30)
    assert m.tick(clock.t).settings_alert is False  # 同じ状態では再通知しない


def test_settings_alert_on_empty_name_after_fw_change():
    clock = FakeClock()
    sn = SettingsNameNotifier()
    pages = [
        b'<script>window.__SOC=90; window.__VER="1.0.4c"; window.__MDNS="nareface.local"; http://nareface</script>',
        b'<script>window.__SOC=88; window.__VER="1.0.5"; http://nareface</script>',  # 設定名マーカー欠落
    ]
    it = iter(pages)
    m = make_monitor(clock=clock, fetch_fn=lambda h, p: next(it), settings_notifier=sn)
    m.tick(clock.t)
    clock.advance(30)
    assert m.tick(clock.t).settings_alert is True
    assert m.tick(clock.t).mdns_name is None


def test_detect_and_ip_change():
    clock = FakeClock()
    hosts = iter(["192.168.0.7", "192.168.0.8"])
    def detect_fn():
        return next(hosts)
    seen = []
    def fetch_fn(h, p):
        seen.append(h)
        return PAGE
    m = BatteryMonitor(host="", detect_fn=detect_fn, fetch_fn=fetch_fn, clock=clock)
    m.tick(clock.t)
    assert seen == ["192.168.0.7"]
    # 自動検出は毎tick実行され設定変更（IP変更）を反映する
    clock.advance(30)
    m.tick(clock.t)
    assert seen[-1] == "192.168.0.8"


def test_detect_not_called_before_fetch_interval_and_retains_on_temp_none():
    clock = FakeClock()
    detect_calls = 0
    results = iter(["cam.local", None])

    def detect_fn():
        nonlocal detect_calls
        detect_calls += 1
        return next(results)

    m = BatteryMonitor(
        host="",
        detect_fn=detect_fn,
        fetch_fn=lambda h, p: PAGE,
        clock=clock,
        fetch_interval=30,
        expire_seconds=75,
        mdns_resolve=lambda _: None,
    )
    first = m.tick(clock.t)
    assert first.state == STATE_OK and first.soc == 99
    assert detect_calls == 1

    # fetch_interval 未到達の毎秒 tick では detect_fn を呼ばない
    for _ in range(10):
        clock.advance(1)
        snap = m.tick(clock.t)
        assert snap.state == STATE_OK and snap.soc == 99
    assert detect_calls == 1

    # 30秒後の検出失敗時は保持値を維持したまま STATE_FAILED
    clock.advance(20)
    failed = m.tick(clock.t)
    assert detect_calls == 2
    assert failed.state == STATE_FAILED and failed.soc == 99


def test_recovery_soc_none_retention_non_lan_load_empty_mdns_and_expiry_boundary():
    clock = FakeClock()
    mdns_calls: list[str] = []
    pages = iter([
        (b'<script>window.__SOC=80; window.__VER="1.0.4c"; window.__MDNS="";</script>', "192.168.0.7"),
        b"no-soc-here",
        b"no-soc-here",
        (b'<script>window.__SOC=75; window.__VER="1.0.5"; window.__MDNS="cam";</script>', "192.168.0.7"),
    ])

    def resolve(name: str):
        mdns_calls.append(name)
        return "192.168.0.7"

    # load_verified が非 LAN IP を返した場合は破棄される
    m = BatteryMonitor(
        host="",
        detect_fn=lambda: None,
        fetch_fn=lambda h, p: next(pages),
        clock=clock,
        fetch_interval=30,
        expire_seconds=75,
        mdns_resolve=resolve,
        load_verified=lambda: "8.8.8.8",
    )
    assert m.tick(clock.t).state == STATE_UNSET

    # 正当なホストで成功（mdns="" なので resolve は呼ばれない）
    m.set_target("192.168.0.7")
    s1 = m.tick(clock.t)
    assert s1.state == STATE_OK and s1.soc == 80 and mdns_calls == []

    # ちょうど expire_seconds (75s) 時点は失効せず、直前失敗からの継続になる
    clock.advance(30)
    s2 = m.tick(clock.t)  # soc=None 応答
    assert s2.state == STATE_FAILED and s2.soc == 80 and s2.version == "1.0.4c"

    clock.advance(45)  # last_success からちょうど 75s
    s3 = m.tick(clock.t)
    assert s3.state == STATE_FAILED and s3.soc == 80

    clock.advance(1)  # 76s -> 失効
    s4 = m.tick(clock.t)
    assert s4.state == STATE_EXPIRED and s4.soc is None

    # EXPIRED から成功で STATE_OK へ復帰
    clock.advance(30)
    s5 = m.tick(clock.t)
    assert s5.state == STATE_OK and s5.soc == 75 and s5.error is None and mdns_calls == ["cam"]
