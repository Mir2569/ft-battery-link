"""Issue #70 OpenVR 仮想バッテリードライバー最小 PoC の合成データ・隔離テスト。"""
from __future__ import annotations

import ctypes
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from unittest.mock import MagicMock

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


def _find_windows_vcvars64() -> Path | None:
    for version in ("18", "2022"):
        for edition in ("Community", "Professional", "Enterprise", "BuildTools"):
            cand = Path(
                rf"C:\Program Files\Microsoft Visual Studio\{version}\{edition}\VC\Auxiliary\Build\vcvars64.bat"
            )
            if cand.is_file():
                return cand
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / (
        r"Microsoft Visual Studio\Installer\vswhere.exe"
    )
    if vswhere.is_file():
        proc = subprocess.run(
            [
                str(vswhere),
                "-latest",
                "-products",
                "*",
                "-requires",
                "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                "-property",
                "installationPath",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        install_dir = (proc.stdout or "").strip()
        if install_dir:
            cand = Path(install_dir) / r"VC\Auxiliary\Build\vcvars64.bat"
            if cand.is_file():
                return cand
    return None


@pytest.fixture(scope="module")
def cpp_state_evaluator(tmp_path_factory):
    """C++ ドライバーの state_json_parser.h を共有ライブラリへビルドし ctypes で呼び出す。"""
    src_cpp = POC_DIR / "src" / "state_json_c_api.cpp"
    inc_dir = POC_DIR / "src"
    out_dir = tmp_path_factory.mktemp("cpp_state_parser")

    if os.name == "nt":
        vcvars = _find_windows_vcvars64()
        if vcvars is None:
            pytest.skip("MSVC (vcvars64.bat) が未導入のため C++ パーサー実行検証をスキップ")
        lib_path = out_dir / "state_json_c_api.dll"
        obj_path = out_dir / "state_json_c_api.obj"
        bat_path = out_dir / "build.bat"
        bat_path.write_text(
            "@echo off\r\n"
            f'call "{vcvars}" >nul\r\n'
            "if errorlevel 1 exit /b 1\r\n"
            "cl /nologo /LD /EHsc /std:c++17 /O2 /W4 /WX /utf-8 "
            f'/I "{inc_dir}" "{src_cpp}" /Fo:"{obj_path}" /Fe:"{lib_path}"\r\n',
            encoding="utf-8",
        )
        subprocess.run(["cmd", "/c", str(bat_path)], check=True)
    else:
        cxx = shutil.which("g++") or shutil.which("c++") or shutil.which("clang++")
        if cxx is None:
            pytest.skip("C++ コンパイラーが未導入のため C++ パーサー実行検証をスキップ")
        lib_path = out_dir / "libstate_json_c_api.so"
        subprocess.run(
            [
                cxx,
                "-shared",
                "-fPIC",
                "-std=c++17",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                f"-I{inc_dir}",
                str(src_cpp),
                "-o",
                str(lib_path),
            ],
            check=True,
        )

    lib = ctypes.CDLL(str(lib_path))
    lib.ftbl_eval_state_file.argtypes = [
        ctypes.c_char_p,
        ctypes.c_int64,
        ctypes.c_int64,
        ctypes.POINTER(ctypes.c_int32),
        ctypes.POINTER(ctypes.c_float),
    ]
    lib.ftbl_eval_state_file.restype = ctypes.c_int

    def evaluate(path: Path, now_epoch_ms: int, default_ttl_seconds: int = 75):
        soc_out = ctypes.c_int32(-1)
        frac_out = ctypes.c_float(0.0)
        connected = bool(
            lib.ftbl_eval_state_file(
                str(path).encode("utf-8"),
                int(now_epoch_ms),
                int(default_ttl_seconds),
                ctypes.byref(soc_out),
                ctypes.byref(frac_out),
            )
        )
        return connected, (int(soc_out.value) if connected else None), (float(frac_out.value) if connected else None)

    evaluate._raw_eval = lib.ftbl_eval_state_file  # type: ignore[attr-defined]
    return evaluate


@pytest.mark.parametrize(
    ("raw_content", "expected_reason"),
    [
        (b"", "file_invalid_size"),
        (b" " * 16385, "file_invalid_size"),
        (b"\xff\xfe\x00", "json_invalid"),
        (b"{broken json", "json_invalid"),
        # 末尾 '}' が欠落した途中切断 JSON
        (b'{"schema_version":1,"status":"ok","soc":42,"updated_at_epoch_ms":1000,"ttl_seconds":75', "json_invalid"),
        # 整数の後ろに余剰文字が続く破損 ("soc":42abc)
        (b'{"status":"ok","soc":42abc,"updated_at_epoch_ms":1000}', "json_invalid"),
        # 時刻整数の後ろに余剰文字が続く破損
        (b'{"status":"ok","soc":42,"updated_at_epoch_ms":1000xyz}', "json_invalid"),
        # 先頭ゼロ整数 ("soc":01)
        (b'{"status":"ok","soc":01,"updated_at_epoch_ms":1000}', "json_invalid"),
        # 末尾カンマ
        (b'{"status":"ok","soc":42,"updated_at_epoch_ms":1000,}', "json_invalid"),
        # ルート '}' の後ろに余剰文字
        (b'{"status":"ok","soc":42,"updated_at_epoch_ms":1000} trailing', "json_invalid"),
        (b'{"status":"ok","soc":42,"updated_at_epoch_ms":1000}}', "json_invalid"),
        # 重複キー
        (b'{"status":"ok","soc":42,"soc":99,"updated_at_epoch_ms":1000}', "json_invalid"),
        # 未エスケープ制御文字・不正エスケープ
        (b'{"status":"ok\x01","soc":42,"updated_at_epoch_ms":1000}', "json_invalid"),
        (b'{"status":"\\x6f\\x6b","soc":42,"updated_at_epoch_ms":1000}', "json_invalid"),
        (b"{}", "status_invalid"),
        (b"[]", "json_not_object"),
        (b"null", "json_not_object"),
        (b"123", "json_not_object"),
        (b'{"status":"ok","soc":42,"updated_at_epoch_ms":-9223372036854775808}', "timestamp_invalid"),
        (b'{"status":"ok","soc":42,"updated_at_epoch_ms":1000,"ttl_seconds":9223372036854776}', "ttl_invalid"),
        (json.dumps({"schema_version": 2, "status": "ok", "soc": 50, "updated_at_epoch_ms": 1000}).encode(), "schema_invalid"),
        (json.dumps({"schema_version": "1", "status": "ok", "soc": 50, "updated_at_epoch_ms": 1000}).encode(), "schema_invalid"),
        (json.dumps({"status": "ok", "updated_at_epoch_ms": 1000}).encode(), "soc_invalid"),
        (json.dumps({"status": "ok", "soc": -1, "updated_at_epoch_ms": 1000}).encode(), "soc_invalid"),
        (json.dumps({"status": "ok", "soc": 101, "updated_at_epoch_ms": 1000}).encode(), "soc_invalid"),
        (json.dumps({"status": "ok", "soc": 50.5, "updated_at_epoch_ms": 1000}).encode(), "soc_invalid"),
        (json.dumps({"status": "ok", "soc": True, "updated_at_epoch_ms": 1000}).encode(), "soc_invalid"),
        (json.dumps({"status": "ok", "soc": "50", "updated_at_epoch_ms": 1000}).encode(), "soc_invalid"),
        (json.dumps({"status": "ok", "soc": 50, "updated_at_epoch_ms": 1000, "ttl_seconds": 0}).encode(), "ttl_invalid"),
        (json.dumps({"status": "ok", "soc": 50, "updated_at_epoch_ms": 1000, "ttl_seconds": "75"}).encode(), "ttl_invalid"),
        (json.dumps({"status": "ok", "soc": 50, "updated_at_epoch_ms": 1000 + 120_000}).encode(), "future_timestamp"),
    ],
)
def test_driver_evaluator_rejects_malformed_state_safely(
    tmp_path: Path, raw_content: bytes, expected_reason: str, cpp_state_evaluator
) -> None:
    """破損・途中切断・余剰文字・範囲外・未来時刻の状態ファイルを Python / C++ 両方で安全に非接続扱いする。"""
    p = tmp_path / "state.json"
    p.write_bytes(raw_content)
    eff = bridge_poc.evaluate_state_file(p, now_epoch_ms=1000)
    assert eff.connected is False
    assert eff.battery_fraction is None
    assert eff.reason == expected_reason

    cpp_connected, cpp_soc, cpp_frac = cpp_state_evaluator(p, 1000)
    assert cpp_connected is False
    assert cpp_soc is None
    assert cpp_frac is None


@pytest.mark.parametrize(
    ("raw_content", "now_ms", "expected_connected", "expected_soc"),
    [
        (
            b'\xef\xbb\xbf{\n  "schema_version": 1,\n  "status": "ok",\n  "soc": 0,\n  "updated_at_epoch_ms": 1000,\n  "ttl_seconds": 75\n}\n',
            76_000,
            True,
            0,
        ),
        (
            b'{"schema_version":1,"status":"ok","soc":100,"updated_at_epoch_ms":1000,"ttl_seconds":75,"extra":{"nested":[true,false,null,1.25]}}',
            1_000,
            True,
            100,
        ),
        (
            b'{"schema_version":1,"status":"ok","soc":42,"updated_at_epoch_ms":1000,"ttl_seconds":75}',
            76_001,
            False,
            None,
        ),
        (
            b'{"schema_version":1,"status":"stopped","soc":null,"updated_at_epoch_ms":1000,"ttl_seconds":75}',
            1_000,
            False,
            None,
        ),
    ],
)
def test_cpp_and_python_state_evaluators_match_on_valid_and_boundary_cases(
    tmp_path: Path,
    raw_content: bytes,
    now_ms: int,
    expected_connected: bool,
    expected_soc: int | None,
    cpp_state_evaluator,
) -> None:
    p = tmp_path / "state_valid.json"
    p.write_bytes(raw_content)
    eff = bridge_poc.evaluate_state_file(p, now_epoch_ms=now_ms)
    cpp_connected, cpp_soc, cpp_frac = cpp_state_evaluator(p, now_ms)
    assert eff.connected is expected_connected
    assert cpp_connected is expected_connected
    assert eff.soc_percent == expected_soc
    assert cpp_soc == expected_soc
    if expected_soc is not None:
        assert cpp_frac == pytest.approx(expected_soc / 100.0)


def test_driver_evaluator_missing_file(tmp_path: Path, cpp_state_evaluator) -> None:
    missing = tmp_path / "missing.json"
    eff = bridge_poc.evaluate_state_file(missing, now_epoch_ms=1000)
    assert eff.connected is False
    assert eff.reason == "file_missing"
    cpp_connected, cpp_soc, _ = cpp_state_evaluator(missing, 1000)
    assert cpp_connected is False and cpp_soc is None


def test_driver_evaluator_unicode_path_and_invalid_utf8_path(
    tmp_path: Path, cpp_state_evaluator
) -> None:
    """日本語および CP932 外の Unicode 文字を含む UTF-8 パスで状態 JSON を読めること。"""
    unicode_dir = tmp_path / "ユーザー_𠮷_テスト"
    unicode_dir.mkdir(parents=True, exist_ok=True)
    state_file = unicode_dir / "openvr_battery_state.json"
    state_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "status": "ok",
                "soc": 63,
                "updated_at_epoch_ms": 1_000,
                "ttl_seconds": 75,
            }
        ),
        encoding="utf-8",
    )
    eff = bridge_poc.evaluate_state_file(state_file, now_epoch_ms=1_000)
    assert eff.connected is True and eff.soc_percent == 63

    cpp_connected, cpp_soc, cpp_frac = cpp_state_evaluator(state_file, 1_000)
    assert cpp_connected is True
    assert cpp_soc == 63
    assert cpp_frac == pytest.approx(0.63)

    # 不正 UTF-8 バイト列を含むパスも安全に非接続扱いになること
    soc_out = ctypes.c_int32(-1)
    frac_out = ctypes.c_float(0.0)
    bad_utf8_connected = bool(
        cpp_state_evaluator._raw_eval(
            b"bad_\xff\xfe_path/state.json",
            1_000,
            75,
            ctypes.byref(soc_out),
            ctypes.byref(frac_out),
        )
    )
    assert bad_utf8_connected is False and soc_out.value == -1


def test_driver_cpp_uses_wide_paths_and_steady_clock() -> None:
    """driver_ftbatterylink.cpp が UTF-16 パスと steady_clock を使用していること。"""
    src = (POC_DIR / "src" / "driver_ftbatterylink.cpp").read_text(encoding="utf-8")
    assert "_wdupenv_s" in src
    assert "ReadStateFileWide" in src
    assert "Utf8ToWide" in src
    assert "has_invalid_custom_path" in src
    assert "has_embedded_nul" in src
    assert "VRSettingsError_UnsetSettingHasNoDefault" in src
    assert "steady_clock" in src
    assert "NowSteadyMs()" in src


def test_is_driver_registered_checks_manifest_and_dll_existence(
    tmp_path: Path, monkeypatch
) -> None:
    """openvrpaths.vrpath の登録先が実在し manifest/DLL が揃う場合のみ True を返すこと。"""
    from ft_battery_link.openvr_bridge import is_driver_registered

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    vrpaths = tmp_path / "openvr" / "openvrpaths.vrpath"
    vrpaths.parent.mkdir(parents=True, exist_ok=True)

    def write_entries(entries: list[object]) -> None:
        vrpaths.write_text(json.dumps({"external_drivers": entries}), encoding="utf-8")

    def make_driver_dir(base: Path, *, manifest: bool = True, dll: bool = True) -> Path:
        d = base / "ftbatterylink"
        d.mkdir(parents=True, exist_ok=True)
        if manifest:
            (d / "driver.vrdrivermanifest").write_text("{}", encoding="utf-8")
        if dll:
            bin_dir = d / "bin" / "win64"
            bin_dir.mkdir(parents=True, exist_ok=True)
            (bin_dir / "driver_ftbatterylink.dll").write_bytes(b"dll")
        return d

    # 1. 存在しない旧パスのみ
    missing_dir = tmp_path / "moved" / "ftbatterylink"
    write_entries([str(missing_dir)])
    assert is_driver_registered() is False

    # 2. manifest のみで DLL 不在
    partial_dir = make_driver_dir(tmp_path / "partial", manifest=True, dll=False)
    write_entries([str(partial_dir)])
    assert is_driver_registered() is False

    # 3. 不正文字（NUL）や空文字のみ → 例外にならず False
    write_entries(["", "   ", f"{partial_dir}\x00bad"])
    assert is_driver_registered() is False

    # 4. manifest + DLL が揃う実在パス
    valid_dir = make_driver_dir(tmp_path / "valid", manifest=True, dll=True)
    write_entries([str(missing_dir), str(valid_dir)])
    assert is_driver_registered() is True

    # 5. 末尾の \. 付きでも normpath 経由で正しく認識
    write_entries([f"{valid_dir}{os.sep}."])
    assert is_driver_registered() is True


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


def test_cached_state_ok_republish_preserves_original_fetch_timestamp(
    tmp_path: Path, cpp_state_evaluator
) -> None:
    """取得周期内に同じ STATE_OK スナップショットを再送しても 75 秒の失効期限が延びないこと。"""
    from ft_battery_link.engine import BatterySnapshot
    from ft_battery_link.openvr_bridge import OpenVRBatteryBridge

    now_mono = [100.0]
    now_wall = [100_000]
    snap = BatterySnapshot(soc=65, version="1.0.5", last_success=100.0, state=STATE_OK)

    prod_file = tmp_path / "prod_state.json"
    poc_file = tmp_path / "poc_state.json"
    prod_bridge = OpenVRBatteryBridge(
        prod_file,
        wall_clock_ms=lambda: now_wall[0],
        mono_clock=lambda: now_mono[0],
    )
    poc_bridge = bridge_poc.OpenVRBatteryStateBridge(
        poc_file,
        wall_clock_ms=lambda: now_wall[0],
        mono_clock=lambda: now_mono[0],
    )

    # 初回取得直後 (t=100s)
    p1 = prod_bridge.publish_snapshot(snap, now_mono=100.0)
    c1 = poc_bridge.publish_snapshot(snap, now_mono=100.0)
    assert p1["updated_at_epoch_ms"] == 100_000
    assert c1["updated_at_epoch_ms"] == 100_000

    # 29秒後のポーラー再送 (last_success=100, now_mono=129, wall=129000ms)
    now_mono[0] = 129.0
    now_wall[0] = 129_000
    p2 = prod_bridge.publish_snapshot(snap, now_mono=129.0)
    c2 = poc_bridge.publish_snapshot(snap, now_mono=129.0)
    assert p2["updated_at_epoch_ms"] == 100_000
    assert c2["updated_at_epoch_ms"] == 100_000

    # ここで異常終了した場合、初回取得から75秒以内 (175000ms) は有効、76秒後 (176000ms) は失効する
    for f in (prod_file, poc_file):
        assert bridge_poc.evaluate_state_file(f, now_epoch_ms=175_000).connected is True
        assert bridge_poc.evaluate_state_file(f, now_epoch_ms=176_000).connected is False
        assert cpp_state_evaluator(f, 175_000)[0] is True
        assert cpp_state_evaluator(f, 176_000)[0] is False


@pytest.mark.parametrize("raw_vrpaths", ["[]", "null", "123", '"not-an-object"', "{broken"])
def test_non_dict_openvrpaths_never_raises_and_gui_starts_cleanly(
    tmp_path: Path, monkeypatch, raw_vrpaths: str
) -> None:
    """openvrpaths.vrpath の最上位が配列や null でも例外にならず GUI が起動できること。"""
    from ft_battery_link import config, gui
    from ft_battery_link.engine import BatterySnapshot
    from ft_battery_link.openvr_bridge import (
        OpenVRBatteryBridge,
        find_steamvr_settings,
        find_vrpathreg,
        is_driver_registered,
    )

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    vrpaths = tmp_path / "openvr" / "openvrpaths.vrpath"
    vrpaths.parent.mkdir(parents=True, exist_ok=True)
    vrpaths.write_text(raw_vrpaths, encoding="utf-8")

    assert is_driver_registered() is False
    assert isinstance(find_vrpathreg(), (Path, type(None)))
    assert isinstance(find_steamvr_settings(), (Path, type(None)))

    monitor = MagicMock()
    monitor.notifier = MagicMock()
    monitor.settings_notifier = MagicMock()
    monitor.clock_now.return_value = 100.0
    monitor.tick.return_value = BatterySnapshot(soc=80, version="1.0.5", last_success=100.0, state=STATE_OK)
    ws = MagicMock(connected=False)
    bridge = OpenVRBatteryBridge(tmp_path / "openvr_battery_state.json")

    try:
        app = gui.App(config.Settings(), monitor, ws, openvr_bridge=bridge)
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    try:
        assert "未登録" in app.wrist_label.cget("text")
    finally:
        app.destroy()


def test_inflight_poller_cannot_overwrite_stopped_on_disable_or_shutdown(tmp_path: Path) -> None:
    """取得待機中に OFF 保存または終了した場合、後から取得が復帰しても stopped が上書きされないこと。"""
    from ft_battery_link import config, gui
    from ft_battery_link.engine import BatterySnapshot
    from ft_battery_link.openvr_bridge import OpenVRBatteryBridge

    state_file = tmp_path / "openvr_battery_state.json"
    bridge = OpenVRBatteryBridge(
        state_file,
        wall_clock_ms=lambda: 200_000,
        mono_clock=lambda: 200.0,
    )

    entered_tick = threading.Event()
    release_tick = threading.Event()
    second_entered = threading.Event()
    second_release = threading.Event()
    call_num = [0]

    def blocking_tick():
        call_num[0] += 1
        if call_num[0] == 1:
            entered_tick.set()
            release_tick.wait(timeout=5.0)
        elif call_num[0] >= 2:
            second_entered.set()
            second_release.wait(timeout=5.0)
        return BatterySnapshot(soc=88, version="1.0.5", last_success=200.0, state=STATE_OK)

    monitor = MagicMock()
    monitor.notifier = MagicMock()
    monitor.settings_notifier = MagicMock()
    monitor.clock_now.return_value = 200.0
    monitor.tick.side_effect = blocking_tick
    ws = MagicMock(connected=False)

    try:
        app = gui.App(config.Settings(), monitor, ws, openvr_bridge=bridge)
    except tk.TclError as exc:
        release_tick.set()
        second_release.set()
        pytest.skip(f"Tk display unavailable: {exc}")

    try:
        assert entered_tick.wait(timeout=3.0)
        # 1. 取得待機中に設定で SteamVR 連携を OFF にして保存
        app.openvr_var.set(False)
        app.save()
        saved_off = json.loads(state_file.read_text(encoding="utf-8"))
        assert saved_off["status"] == "stopped" and saved_off["soc"] is None

        # 待機していた取得を復帰させても stopped が維持されること
        release_tick.set()
        assert second_entered.wait(timeout=3.0)
        after_late_fetch = json.loads(state_file.read_text(encoding="utf-8"))
        assert after_late_fetch["status"] == "stopped" and after_late_fetch["soc"] is None

        # 2. 再有効化して保存すると即座に ok が公開されること
        app.openvr_var.set(True)
        app.save()
        reenabled = json.loads(state_file.read_text(encoding="utf-8"))
        assert reenabled["status"] == "ok" and reenabled["soc"] == 88

        # 3. 2回目の取得がブロックしたまま終了 (join タイムアウト超過模擬) しても stopped が残ること
        app._stop.set()
        app._close_openvr_bridge()
        # 終了後は再有効化要求と遅延公開のどちらも無視する。
        assert bridge.set_enabled(True) is None
        bridge.publish_snapshot(BatterySnapshot(99, None, 200.0, STATE_OK))
        second_release.set()
        app._poller_thread.join(timeout=2.0)
        assert not app._poller_thread.is_alive()

        final_data = json.loads(state_file.read_text(encoding="utf-8"))
        assert final_data["status"] == "stopped" and final_data["soc"] is None
    finally:
        release_tick.set()
        second_release.set()
        app.destroy()


def test_setup_iss_contains_steamvr_driver_register_and_unregister() -> None:
    """インストーラー定義に openvrpaths.vrpath runtime 探索・終了コード検証・手動案内が含まれること。"""
    iss = (REPO_ROOT / "scripts" / "setup.iss").read_text(encoding="utf-8-sig")
    assert "SteamVRDriver" in iss
    assert "openvrpaths.vrpath" in iss
    assert "ExtractJsonStringArray(JsonText, 'runtime', Runtimes)" in iss
    assert "ExtractJsonStringArray(JsonText, 'external_drivers', Drivers)" in iss
    assert "vrpathreg.exe" in iss
    assert "Result := ResultCode = 0;" in iss
    assert "SteamVRRegisterFailed" in iss
    assert "SteamVRUnregisterFailed" in iss
    assert "RunVRPathReg('adddriver'" in iss
    assert "RunVRPathReg('removedriver'" in iss
    assert "openvr_battery_state.json" in iss


@pytest.mark.parametrize("mode", ["manual", "to_auto", "auto", "back"])
def test_switch_rejects_old_readings(tmp_path, monkeypatch, mode):
    from ft_battery_link import config, gui, openvr_bridge

    a, b = "a.local", "b.local"
    path = tmp_path / "state.json"
    history = []
    original = openvr_bridge._atomic_write_json

    def record(file, payload):
        original(file, payload)
        history.append(json.loads(path.read_text(encoding="utf-8"))["soc"])

    monkeypatch.setattr(openvr_bridge, "_atomic_write_json", record)
    entered, release = threading.Event(), threading.Event()
    switched, proceed = threading.Event(), threading.Event()
    detected = [a if mode == "auto" else b]
    calls = []

    def fetch(host, port):
        calls.append(host)
        if len(calls) == 1:
            return b"window.__SOC=80;"
        if len(calls) == 2 and mode != "auto":
            entered.set()
            release.wait(5)
            return b"window.__SOC=79;"
        if not switched.is_set():
            switched.set()
            proceed.wait(5)
            raise FetchError("offline")
        return b"window.__SOC=0;"

    settings = config.Settings(device_host="" if mode == "auto" else a)
    monitor = BatteryMonitor(host=settings.device_host, detect_fn=lambda: detected[0],
                             fetch_fn=fetch, fetch_interval=100)
    bridge = openvr_bridge.OpenVRBatteryBridge(path)
    try:
        app = gui.App(settings, monitor, MagicMock(connected=False), openvr_bridge=bridge)
    except tk.TclError as exc:
        pytest.skip(str(exc))
    try:
        def drain():
            done = threading.Event()
            app._commands.put(done.set)
            assert done.wait(3)

        drain()
        # コマンドの処理開始は取得完了より前なので、次の開始まで待つ。
        drain()
        assert history[-1] == 80
        if mode == "auto":
            detected[0] = b
            app._commands.put("test")
        else:
            app.test_connection()
            assert entered.wait(3)
            assert history[-1] == 80
            app.host_var.set("" if mode == "to_auto" else b)
            app.save()
            assert history[-1] is None
            if mode == "back":
                app.host_var.set(a)
                app.save()
            release.set()
        assert switched.wait(3)
        assert history[-1] is None and app._snapshot.soc is None
        proceed.set()
        drain()
        assert calls[-1] == (a if mode == "back" else b)
        assert 79 not in history
        if mode != "back":
            assert history[-1] is None
            app._commands.put("test")
            drain()
        assert history[-1] == 0 and app._snapshot.soc == 0
        while not app._ui_events.empty():
            app._ui_events.get_nowait()()
        assert str(app.conn_btn.cget("state")) == "normal"
        app.save()
        assert history[-1] == 0
    finally:
        release.set()
        proceed.set()
        app.destroy()
