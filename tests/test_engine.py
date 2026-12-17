from ft_battery_bridge.engine import BatteryMonitor, STATE_EXPIRED, STATE_FAILED, STATE_OK, STATE_UNSET
from ft_battery_bridge.notify import ThresholdNotifier


class FakeClock:
    def __init__(self, t0: float = 1000.0):
        self.t = t0

    def now(self) -> float:
        return self.t

    def advance(self, dt: float) -> float:
        self.t += dt
        return self.t


PAGE = b'<script>window.__SOC=99; window.__VER="1.0.4c";</script>'


def make_monitor(clock=None, fetch_fn=None, host="cam.local", notifier=None, **kw):
    return BatteryMonitor(
        host=host,
        fetch_fn=fetch_fn or (lambda h, p: PAGE),
        clock=clock or FakeClock(),
        fetch_interval=kw.get("fetch_interval", 30),
        expire_seconds=kw.get("expire_seconds", 75),
        notifier=notifier,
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
    from ft_battery_bridge.fetch import FetchError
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
        from ft_battery_bridge.fetch import FetchError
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
        return f"<script>window.__SOC={soc};</script>".encode()
    values = iter([99, 20, 19])
    def fetch_fn(h, p):
        return fetch_soc(next(values))
    m = make_monitor(clock=clock, fetch_fn=fetch_fn, notifier=notifier)
    assert m.tick(clock.t).notification_level is None
    clock.advance(30)
    assert m.tick(clock.t).notification_level == 20
    clock.advance(30)
    assert m.tick(clock.t).notification_level is None


def test_detect_and_ip_change():
    clock = FakeClock()
    hosts = iter(["cam1.local", "cam2.local"])
    def detect_fn():
        return next(hosts)
    seen = []
    def fetch_fn(h, p):
        seen.append(h)
        return PAGE
    m = BatteryMonitor(host="", detect_fn=detect_fn, fetch_fn=fetch_fn, clock=clock)
    m.tick(clock.t)
    assert seen == ["cam1.local"]
    # 取得失敗（IP変更想定）後の次のtickで再検出される
    from ft_battery_bridge.fetch import FetchError
    def failing(h, p):
        seen.append(h)
        raise FetchError("gone")
    m._fetch_fn = failing
    clock.advance(30)
    m.tick(clock.t)  # キャッシュされた cam1 で失敗
    clock.advance(30)
    m.tick(clock.t)  # 失敗状態なので再検出 → cam2 を照会
    assert seen[-1] == "cam2.local"
