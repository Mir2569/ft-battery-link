import importlib.util
import sys
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from ft_battery_link import __main__ as entry, auto_start

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("frozen, preview, saved, registered, expected", [
    (True, False, False, True, True),
    (True, False, True, False, False),
    (False, False, True, False, True),
    (True, True, True, True, False),
])
def test_auto_start_on_launch(monkeypatch, frozen, preview, saved, registered, expected):
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(sys, "argv", ["link", "--preview"] if preview else ["link"])
    read = MagicMock(return_value=registered)
    read_min = MagicMock(return_value=False)
    load = MagicMock(return_value=entry.Settings(auto_start=saved, use_baballonia_detection=False))
    monkeypatch.setattr(entry, "registered_here", read)
    monkeypatch.setattr(entry, "registered_minimized", read_min)
    monkeypatch.setattr(entry, "load_settings", load)
    monkeypatch.setattr(entry, "migrate_legacy", lambda: True)
    for name in ("App", "XSOverlayClient", "OpenVRBatteryBridge", "BatteryMonitor"):
        monkeypatch.setattr(entry, name, MagicMock())

    assert entry._run() == 0
    assert entry.App.call_args.args[0].auto_start is expected
    assert read.call_count == int(frozen and not preview)
    assert load.call_count == int(not preview)


def test_auto_start_minimized_synced_on_launch(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "argv", ["link"])
    monkeypatch.setattr(entry, "registered_here", lambda: True)
    monkeypatch.setattr(entry, "registered_minimized", lambda: True)
    monkeypatch.setattr(
        entry,
        "load_settings",
        lambda: entry.Settings(auto_start=False, auto_start_minimized=False, use_baballonia_detection=False),
    )
    monkeypatch.setattr(entry, "migrate_legacy", lambda: True)
    for name in ("App", "XSOverlayClient", "OpenVRBatteryBridge", "BatteryMonitor"):
        monkeypatch.setattr(entry, name, MagicMock())

    assert entry._run() == 0
    passed_settings = entry.App.call_args.args[0]
    assert passed_settings.auto_start is True
    assert passed_settings.auto_start_minimized is True


def test_registration_follows_only_current_exe(monkeypatch):
    registry = MagicMock()
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "X:/テスト App/Link.exe")
    registry.QueryValueEx.return_value = (r'"x:\テスト App\link.exe"', registry.REG_SZ)
    assert auto_start.registered_here()
    assert not auto_start.registered_minimized()
    monkeypatch.setattr(sys, "executable", "X:/Moved/Link.exe")
    assert not auto_start.registered_here()
    assert not auto_start.registered_minimized()
    assert auto_start.disable()
    registry.DeleteValue.assert_not_called()
    assert auto_start.enable()
    registry.QueryValueEx.return_value = (registry.SetValueEx.call_args.args[-1], registry.REG_SZ)
    assert auto_start.registered_here()
    assert not auto_start.registered_minimized()
    assert auto_start.enable(minimized=True)
    registry.QueryValueEx.return_value = (registry.SetValueEx.call_args.args[-1], registry.REG_SZ)
    assert auto_start.registered_here()
    assert auto_start.registered_minimized()
    assert auto_start.disable()
    registry.DeleteValue.assert_called_once()
    assert registry.DeleteValue.call_args.args[1] == "FTBatteryLink"
    assert registry.SetValueEx.call_args.args[1] == "FTBatteryLink"
    assert registry.QueryValueEx.call_args.args[1] == "FTBatteryLink"
    registry.QueryValueEx.side_effect = FileNotFoundError
    assert not auto_start.registered_here()
    assert not auto_start.registered_minimized()
    assert auto_start.disable()
    registry.QueryValueEx.side_effect = PermissionError
    assert not auto_start.registered_here()
    assert not auto_start.registered_minimized()
    assert not auto_start.disable()


def test_build_uses_only_zip_contents_and_hashes_both(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("build", ROOT / "scripts/build.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    monkeypatch.setattr(build, "DIST", tmp_path)
    portable = tmp_path / "FT-Battery-Link-Portable.zip"
    (tmp_path / "unrelated.txt").write_bytes(b"private")
    files = {"ft-battery-link.exe", "LICENSE", "lib/pystray/__init__.py", "licenses/six/LICENSE"}
    with zipfile.ZipFile(portable, "w") as archive:
        for name in files:
            archive.writestr(name, b"sample")

    def compile_setup(cmd, check):
        assert check and cmd[0] == "ISCC.exe"
        assert cmd[1].startswith("/DAppVersion=")
        payload = Path(cmd[2].removeprefix("/DPayload="))
        for lang, phrase in (("ja", "個人が開発する非公式アプリ"), ("en", "unofficial app")):
            notice = (payload.parent / f"license.{lang}.txt").read_text(encoding="utf-8-sig")
            assert phrase in notice and notice.endswith("\n\nsample")
        assert {p.relative_to(payload).as_posix() for p in payload.rglob("*") if p.is_file()} == files
        output = Path(cmd[3].removeprefix("/O"))
        (output / "FT-Battery-Link-Setup.exe").write_bytes(b"abc")

    monkeypatch.setattr(build.subprocess, "run", compile_setup)
    setup = build.build_setup(portable, "ISCC.exe")
    build.write_checksums([portable, setup])
    lines = (tmp_path / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines()
    assert len(lines) == 2 and lines[0].endswith("  " + portable.name)
    assert lines[1] == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad  " + setup.name


def test_spec_run_and_iss_bytecode_and_uninstall_contracts():
    import ast

    run_text = (ROOT / "run.py").read_text(encoding="utf-8")
    spec_text = (ROOT / "ft-battery-link.spec").read_text(encoding="utf-8")
    iss_text = (ROOT / "scripts/setup.iss").read_text(encoding="utf-8-sig")

    assert "sys.dont_write_bytecode = True" in run_text
    assert "('B', None, 'OPTION')" in spec_text
    assert "ft_battery_link/data" not in spec_text

    tree = ast.parse(spec_text)
    excludes = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Analysis":
            for kw in node.keywords:
                if kw.arg == "excludes" and isinstance(kw.value, (ast.List, ast.Tuple, ast.Set)):
                    excludes.update(
                        elt.value for elt in kw.value.elts
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                    )
    assert {"pystray", "PIL.ImageMath", "PIL._imagingmath"} <= excludes

    assert "[UninstallDelete]" in iss_text
    assert r"{app}\lib\pystray\__pycache__" in iss_text
    assert r"{app}\lib\pystray\_util\__pycache__" in iss_text


def test_icons_render_without_pillow_imagemath(monkeypatch, tmp_path):
    from ft_battery_link import icons

    monkeypatch.setitem(sys.modules, "PIL.ImageMath", None)
    monkeypatch.setitem(sys.modules, "PIL._imagingmath", None)
    app_img = icons.render_app_icon(64)
    tray_img = icons.render_tray_icon(50, 64)
    assert app_img.size == (64, 64)
    assert tray_img.size == (64, 64)
    ico_path, png_path = icons.save_icon_assets(tmp_path, ico_sizes=(64, 32))
    assert ico_path.exists() and ico_path.stat().st_size > 0
    assert png_path.exists() and png_path.stat().st_size > 0


def test_verify_exe_archive_checks_carchive_and_embedded_pyz(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("build", ROOT / "scripts/build.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    exe_path = tmp_path / "ft-battery-link.exe"
    exe_path.write_bytes(b"stub")

    def install_reader(carchive_toc, pyz_toc):
        class _FakePyz:
            toc = pyz_toc

        class _FakeReader:
            def __init__(self, filename):
                assert filename == str(exe_path)
                self.toc = carchive_toc

            def open_embedded_archive(self, name):
                assert name == "PYZ.pyz"
                return _FakePyz()

        monkeypatch.setattr("PyInstaller.archive.readers.CArchiveReader", _FakeReader)

    base_carchive = {
        r"PIL\_imaging.cp312-win_amd64.pyd": (0, 0, 0, 0, "b"),
        "PYZ.pyz": (0, 0, 0, 0, "z"),
    }
    base_pyz = {"PIL.Image": (0, 0, 0), "ft_battery_link.icons": (0, 0, 0)}

    # 1. 正常系: コア要素があり ImageMath 系が含まれない
    install_reader(base_carchive, base_pyz)
    build.verify_exe_archive(exe_path)

    # 2. 異常系: Pillow コア要素が欠落していれば空振りさせず失敗する
    install_reader({"PYZ.pyz": (0, 0, 0, 0, "z")}, base_pyz)
    with pytest.raises(RuntimeError, match="expected Pillow core entries"):
        build.verify_exe_archive(exe_path)

    install_reader(base_carchive, {"ft_battery_link.icons": (0, 0, 0)})
    with pytest.raises(RuntimeError, match="expected Pillow core entries"):
        build.verify_exe_archive(exe_path)

    # 3. 異常系: CArchive に _imagingmath*.pyd が混入していれば失敗する
    install_reader(
        {**base_carchive, r"PIL\_imagingmath.cp312-win_amd64.pyd": (0, 0, 0, 0, "b")},
        base_pyz,
    )
    with pytest.raises(RuntimeError, match="Forbidden Pillow ImageMath"):
        build.verify_exe_archive(exe_path)

    # 4. 異常系: 埋め込み PYZ に PIL.ImageMath / PIL._imagingmath が混入していれば失敗する
    for mod in ("PIL.ImageMath", "PIL._imagingmath"):
        install_reader(base_carchive, {**base_pyz, mod: (0, 0, 0)})
        with pytest.raises(RuntimeError, match="Forbidden Pillow ImageMath"):
            build.verify_exe_archive(exe_path)


def test_ci_sha_pins_upx_disabled_and_localappdata_cleanup_contracts():
    import ast
    import re

    spec_text = (ROOT / "ft-battery-link.spec").read_text(encoding="utf-8")
    tree = ast.parse(spec_text)
    upx_values = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "EXE":
            for kw in node.keywords:
                if kw.arg == "upx":
                    upx_values.append(kw.value.value if isinstance(kw.value, ast.Constant) else object())
    assert len(upx_values) == 1 and upx_values[0] is False

    iss_text = (ROOT / "scripts/setup.iss").read_text(encoding="utf-8-sig")
    m = re.search(
        r"if\s+CurUninstallStep\s*=\s*usUninstall\s+then\s+begin(.*?)"
        r"if\s+CurUninstallStep\s*<>\s*usPostUninstall\s+then\s+Exit;",
        iss_text,
        re.DOTALL | re.IGNORECASE,
    )
    assert m is not None
    # Inno Setup 定数（{localappdata} 等）は残し、空白を含む通常コメントだけ除去して順序確認する
    uninstall_body = m.group(1)
    assign_m = re.search(
        r"LocalStateFile\s*:=\s*ExpandConstant\('\{localappdata\}\\FTBatteryLink\\openvr_battery_state\.json'\);",
        uninstall_body,
        re.IGNORECASE,
    )
    del_m = re.search(
        r"if\s+FileExists\(LocalStateFile\)\s+then\s+DeleteFile\(LocalStateFile\);",
        uninstall_body,
        re.IGNORECASE,
    )
    rm_m = re.search(
        r"RemoveDir\(ExpandConstant\('\{localappdata\}\\FTBatteryLink'\)\);",
        uninstall_body,
        re.IGNORECASE,
    )
    assert assign_m is not None and del_m is not None and rm_m is not None
    assert assign_m.end() < del_m.start() < del_m.end() < rm_m.start()
    # DeleteFile の if 文の中に RemoveDir が入っていないこと（空ディレクトリのみ残った場合も削除）
    assert not re.search(
        r"if\s+FileExists\(LocalStateFile\)\s+then\s+begin.*?RemoveDir",
        uninstall_body,
        re.DOTALL | re.IGNORECASE,
    )

    ci_text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    # 通常形式・フロー形式（{ uses: ... }）の双方の uses 指定を捕捉する
    uses_refs = [
        match.group(2)
        for match in re.finditer(
            r"(?:^|[\s{,])(?:-\s+)?uses:\s*(['\"]?)([^\s#,}'\"]+)\1",
            ci_text,
            re.MULTILINE,
        )
    ]
    assert len(uses_refs) >= 5
    sha_pin_re = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*@[0-9a-f]{40}$")
    assert all(sha_pin_re.fullmatch(ref) for ref in uses_refs), uses_refs


def test_build_portable_is_atomic_on_error(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("build", ROOT / "scripts/build.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    monkeypatch.setattr(build, "DIST", tmp_path)
    (tmp_path / "ft-battery-link.exe").write_bytes(b"exe")
    monkeypatch.setattr(build.subprocess, "run", lambda *a, **k: None)

    class _BadDist:
        files = []

        def locate_file(self, p):
            return tmp_path / p

    monkeypatch.setattr(build, "distribution", lambda _name: _BadDist())
    with pytest.raises(RuntimeError):
        build.build_portable()
    assert not (tmp_path / "FT-Battery-Link-Portable.zip").exists()
    assert list(tmp_path.glob("*.tmp")) == []
