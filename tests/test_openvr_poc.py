"""Issue #70 OpenVR 仮想バッテリードライバー最小 PoC の合成データ・隔離テスト。"""
from __future__ import annotations

import importlib.util
import json
import struct
import sys
from pathlib import Path

import pytest

from ft_battery_link.engine import (
    STATE_EXPIRED,
    STATE_FAILED,
    STATE_OK,
    STATE_UNSET,
    BatteryMonitor,
)
from ft_battery_link.fetch import FetchError

REPO_ROOT = Path(__file__).resolve().parents[1]
POC_DIR = REPO_ROOT / "poc" / "openvr_driver"


def _load_poc_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, POC_DIR / filename)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


bridge_poc = _load_poc_module("ft_openvr_bridge_poc", "bridge_poc.py")
icons_poc = _load_poc_module("ft_openvr_icons_poc", "generate_poc_icons.py")


def test_reuse_existing_monitor_without_extra_device_fetch(tmp_path: Path) -> None:
    """既存の BatteryMonitor を再利用し、0%/100%/更新/未取得/失効/終了時を区別する。"""
    now_mono = [0.0]
    now_wall_ms = [1_700_000_000_000]
    fetch_calls = [0]
    responses: list[tuple[bytes, str] | Exception] = [
        (b"<script>window.__MDNS='nareface';</script>", "192.0.2.10"),  # 未取得
        (b"<script>window.__SOC=100;window.__VER='1.0.5';window.__MDNS='nareface';</script>", "192.0.2.10"),
        (b"<script>window.__SOC=42;window.__VER='1.0.5';window.__MDNS='nareface';</script>", "192.0.2.10"),
        (b"<script>window.__SOC=0;window.__VER='1.0.5';window.__MDNS='nareface';</script>", "192.0.2.10"),
        FetchError("timeout"),
        FetchError("timeout"),
        FetchError("timeout"),
    ]

    def fake_fetch(_host: str, _port: int) -> tuple[bytes, str]:
        idx = fetch_calls[0]
        fetch_calls[0] += 1
        item = responses[idx]
        if isinstance(item, Exception):
            raise item
        return item

    monitor = BatteryMonitor(
        host="192.0.2.10",
        fetch_fn=fake_fetch,
        clock=lambda: now_mono[0],
        mdns_resolve=lambda _name: "192.0.2.10",
    )
    state_file = tmp_path / "openvr_battery_state.json"
    bridge = bridge_poc.OpenVRBatteryStateBridge(
        state_file,
        wall_clock_ms=lambda: now_wall_ms[0],
        mono_clock=lambda: now_mono[0],
    )

    # 1. 未取得（マーカー欠落）
    snap = monitor.tick(0.0)
    assert snap.state == STATE_FAILED and snap.soc is None
    bridge.publish_snapshot(snap, now_mono=0.0)
    assert fetch_calls[0] == 1  # 追加通信なし
    eff = bridge_poc.evaluate_state_file(state_file, now_epoch_ms=now_wall_ms[0])
    assert eff.connected is False
    assert eff.battery_fraction is None

    # 2. 100% 取得
    now_mono[0] = 30.0
    now_wall_ms[0] = 1_700_000_030_000
    snap = monitor.tick(30.0)
    assert snap.state == STATE_OK and snap.soc == 100
    bridge.publish_snapshot(snap, now_mono=30.0)
    assert fetch_calls[0] == 2
    eff = bridge_poc.evaluate_state_file(state_file, now_epoch_ms=now_wall_ms[0])
    assert eff.connected is True
    assert eff.soc_percent == 100
    assert eff.battery_fraction == pytest.approx(1.0)

    # 3. 42% へ更新（同じスナップショットを複数回書き出しても機器通信は増えない）
    now_mono[0] = 60.0
    now_wall_ms[0] = 1_700_000_060_000
    snap = monitor.tick(60.0)
    assert snap.state == STATE_OK and snap.soc == 42
    bridge.publish_snapshot(snap, now_mono=60.0)
    bridge.publish_snapshot(snap, now_mono=60.0)
    assert fetch_calls[0] == 3
    eff = bridge_poc.evaluate_state_file(state_file, now_epoch_ms=now_wall_ms[0])
    assert eff.connected is True
    assert eff.soc_percent == 42
    assert eff.battery_fraction == pytest.approx(0.42)

    # 4. 0% 取得（未取得 None と厳密に区別される）
    now_mono[0] = 90.0
    now_wall_ms[0] = 1_700_000_090_000
    snap = monitor.tick(90.0)
    assert snap.state == STATE_OK and snap.soc == 0
    bridge.publish_snapshot(snap, now_mono=90.0)
    assert fetch_calls[0] == 4
    eff = bridge_poc.evaluate_state_file(state_file, now_epoch_ms=now_wall_ms[0])
    assert eff.connected is True
    assert eff.soc_percent == 0
    assert eff.battery_fraction == pytest.approx(0.0)

    # 5. 一時失敗（30秒経過・失効前）→ 前回値 0% を保持しつつ、基準時刻は最終成功時刻を維持
    now_mono[0] = 120.0
    now_wall_ms[0] = 1_700_000_120_000
    snap = monitor.tick(120.0)
    assert snap.state == STATE_FAILED and snap.soc == 0
    payload = bridge.publish_snapshot(snap, now_mono=120.0)
    assert payload["updated_at_epoch_ms"] == 1_700_000_090_000
    eff = bridge_poc.evaluate_state_file(state_file, now_epoch_ms=now_wall_ms[0])
    assert eff.connected is True and eff.soc_percent == 0

    # 6. 失効（90s から 76s 経過 = 166s）→ 書き出しがなくてもドライバー側 TTL で失効
    eff_ttl = bridge_poc.evaluate_state_file(state_file, now_epoch_ms=1_700_000_166_000)
    assert eff_ttl.connected is False
    assert eff_ttl.reason == "ttl_expired"

    # 7. エンジン側も失効（180s）→ status=expired を書き出す
    now_mono[0] = 180.0
    now_wall_ms[0] = 1_700_000_180_000
    snap = monitor.tick(180.0)
    assert snap.state == STATE_EXPIRED and snap.soc is None
    bridge.publish_snapshot(snap, now_mono=180.0)
    eff_exp = bridge_poc.evaluate_state_file(state_file, now_epoch_ms=now_wall_ms[0])
    assert eff_exp.connected is False
    assert eff_exp.reason == "inactive:expired"

    # 8. 接続先切替時 → STATE_UNSET
    monitor.set_target("")
    snap_unset = monitor.tick(180.0)
    assert snap_unset.state == STATE_UNSET and snap_unset.soc is None
    bridge.publish_snapshot(snap_unset, now_mono=180.0)
    eff_unset = bridge_poc.evaluate_state_file(state_file, now_epoch_ms=now_wall_ms[0])
    assert eff_unset.connected is False
    assert eff_unset.reason == "inactive:unset"

    # 9. アプリ正常終了時 → status=stopped
    bridge.mark_stopped()
    eff_stop = bridge_poc.evaluate_state_file(state_file, now_epoch_ms=now_wall_ms[0])
    assert eff_stop.connected is False
    assert eff_stop.reason == "inactive:stopped"


@pytest.mark.parametrize(
    ("raw_content", "expected_reason"),
    [
        (b"", "file_invalid_size"),
        (b"{broken json", "json_invalid"),
        (b"[]", "json_not_object"),
        (json.dumps({"status": "ok", "soc": -1, "updated_at_epoch_ms": 1000}).encode(), "soc_invalid"),
        (json.dumps({"status": "ok", "soc": 101, "updated_at_epoch_ms": 1000}).encode(), "soc_invalid"),
        (json.dumps({"status": "ok", "soc": 50.5, "updated_at_epoch_ms": 1000}).encode(), "soc_invalid"),
        (json.dumps({"status": "ok", "soc": True, "updated_at_epoch_ms": 1000}).encode(), "soc_invalid"),
        (json.dumps({"status": "ok", "soc": 50, "updated_at_epoch_ms": 1000 + 120_000}).encode(), "future_timestamp"),
    ],
)
def test_driver_evaluator_rejects_malformed_state_safely(
    tmp_path: Path, raw_content: bytes, expected_reason: str
) -> None:
    """破損・範囲外・未来時刻の状態ファイルを安全に無効扱いする。"""
    p = tmp_path / "state.json"
    p.write_bytes(raw_content)
    eff = bridge_poc.evaluate_state_file(p, now_epoch_ms=1000)
    assert eff.connected is False
    assert eff.battery_fraction is None
    assert eff.reason == expected_reason


def test_driver_evaluator_missing_file(tmp_path: Path) -> None:
    eff = bridge_poc.evaluate_state_file(tmp_path / "missing.json", now_epoch_ms=1000)
    assert eff.connected is False
    assert eff.reason == "file_missing"


def test_driver_package_manifests_conform_to_openvr_spec() -> None:
    """driver.vrdrivermanifest / default.vrsettings / driver.vrresources の整合性を検証する。"""
    pkg = POC_DIR / "driver_package"
    manifest = json.loads((pkg / "driver.vrdrivermanifest").read_text(encoding="utf-8"))
    assert manifest["name"] == "ftbatterylink"
    assert manifest["alwaysActivate"] is True
    assert manifest["prefersUpperDeviceIndices"] is False
    assert manifest["resourceOnly"] is False
    assert manifest["hmd_presence"] == []

    settings = json.loads((pkg / "resources" / "settings" / "default.vrsettings").read_text(encoding="utf-8"))
    sec = settings["driver_ftbatterylink"]
    assert sec["enable"] is True
    assert sec["blocked_by_safe_mode"] is False
    assert sec["loadPriority"] < 0
    assert sec["device_class"] == "controller"
    assert sec["pose_is_valid"] is True
    assert sec["hidden_y_meters"] <= -100.0

    resources = json.loads((pkg / "resources" / "driver.vrresources").read_text(encoding="utf-8"))
    assert resources["jsonid"] == "vrresources"
    assert "FT" in resources["statusicons"]
    assert resources["statusicons"]["Controller"]["Alias"] == "FT"
    assert resources["statusicons"]["GenericTracker"]["Alias"] == "FT"

    input_profile = json.loads(
        (pkg / "resources" / "input" / "ftbatterylink_profile.json").read_text(encoding="utf-8")
    )
    assert input_profile["jsonid"] == "input_profile"
    assert input_profile["controller_type"] == "ftbatterylink_battery"

    loc = json.loads(
        (pkg / "resources" / "localization" / "localization.json").read_text(encoding="utf-8")
    )
    assert isinstance(loc, list) and len(loc) >= 2


def test_generate_poc_icons_produces_valid_32_and_64_pngs(tmp_path: Path) -> None:
    """SteamVR 規約の 32x32 および 64x64 (@2x) 自作 PNG と不可視レンダーモデルが生成されること。"""
    icons_dir = tmp_path / "resources" / "icons"
    files = icons_poc.generate_icons(icons_dir)
    assert len(files) == 6
    for path in files:
        data = path.read_bytes()
        assert data.startswith(b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        expected = 64 if "@2x" in path.name else 32
        assert (width, height) == (expected, expected)
    rm_dir = tmp_path / "resources" / "rendermodels" / "ftbatterylink_ft"
    assert (rm_dir / "ftbatterylink_ft.obj").is_file()
    assert (rm_dir / "ftbatterylink_ft.mtl").is_file()
    assert (rm_dir / "ftbatterylink_ft.tga").is_file()


def test_production_openvr_bridge_and_settings_helpers(tmp_path: Path) -> None:
    """本番モジュール ft_battery_link.openvr_bridge の書き出し・バックアップ・設定更新を検証する。"""
    from ft_battery_link.engine import BatterySnapshot
    from ft_battery_link.openvr_bridge import (
        OpenVRBatteryBridge,
        ensure_activate_multiple_drivers,
    )

    state_file = tmp_path / "openvr_battery_state.json"
    bridge = OpenVRBatteryBridge(
        state_file,
        wall_clock_ms=lambda: 1_700_000_000_000,
        mono_clock=lambda: 100.0,
    )
    snap = BatterySnapshot(soc=77, version="1.0.5", last_success=100.0, state=STATE_OK)
    payload = bridge.publish_snapshot(snap, now_mono=100.0)
    assert payload["status"] == "ok" and payload["soc"] == 77
    eff = bridge_poc.evaluate_state_file(state_file, now_epoch_ms=1_700_000_000_000)
    assert eff.connected is True and eff.soc_percent == 77

    bridge.mark_stopped()
    eff_stop = bridge_poc.evaluate_state_file(state_file, now_epoch_ms=1_700_000_000_000)
    assert eff_stop.connected is False and eff_stop.reason == "inactive:stopped"

    # steamvr.vrsettings の activateMultipleDrivers バックアップ付き有効化
    svr = tmp_path / "steamvr.vrsettings"
    svr.write_text(json.dumps({"steamvr": {"enableHomeApp": True}}), encoding="utf-8")
    ok, changed = ensure_activate_multiple_drivers(svr)
    assert ok is True and changed is True
    assert (tmp_path / "steamvr.vrsettings.ftbatterylink.bak").is_file()
    updated = json.loads(svr.read_text(encoding="utf-8"))
    assert updated["steamvr"]["activateMultipleDrivers"] is True
    # 2回目は変更なし
    ok2, changed2 = ensure_activate_multiple_drivers(svr)
    assert ok2 is True and changed2 is False


def test_setup_iss_contains_steamvr_driver_register_and_unregister() -> None:
    """インストーラー定義に SteamVR ドライバーの登録・解除が含まれること。"""
    iss = (REPO_ROOT / "scripts" / "setup.iss").read_text(encoding="utf-8-sig")
    assert "SteamVRDriver" in iss
    assert "vrpathreg.exe" in iss
    assert "RunVRPathReg('adddriver'" in iss
    assert "RunVRPathReg('removedriver'" in iss
    assert "openvr_battery_state.json" in iss
