import importlib.util
import sys
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

from ft_battery_bridge import auto_start

ROOT = Path(__file__).resolve().parents[1]


def test_registration_follows_only_current_exe(monkeypatch):
    registry = MagicMock()
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "X:/テスト App/Bridge.exe")
    registry.QueryValueEx.return_value = (r'"x:\テスト App\bridge.exe"', registry.REG_SZ)
    assert auto_start.registered_here()
    monkeypatch.setattr(sys, "executable", "X:/Moved/Bridge.exe")
    assert not auto_start.registered_here()
    assert auto_start.disable()
    registry.DeleteValue.assert_not_called()
    assert auto_start.enable()
    registry.QueryValueEx.return_value = (registry.SetValueEx.call_args.args[-1], registry.REG_SZ)
    assert auto_start.registered_here()
    assert auto_start.disable()
    registry.DeleteValue.assert_called_once()
    registry.QueryValueEx.side_effect = FileNotFoundError
    assert not auto_start.registered_here()
    assert auto_start.disable()
    registry.QueryValueEx.side_effect = PermissionError
    assert not auto_start.registered_here()
    assert not auto_start.disable()


def test_build_uses_only_zip_contents_and_hashes_both(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("build", ROOT / "scripts/build.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    monkeypatch.setattr(build, "DIST", tmp_path)
    portable = tmp_path / "FT-Battery-Bridge-Portable.zip"
    (tmp_path / "unrelated.txt").write_bytes(b"private")
    files = {"ft-battery-bridge.exe", "LICENSE", "lib/pystray/__init__.py", "licenses/six/LICENSE"}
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
        (output / "FT-Battery-Bridge-Setup.exe").write_bytes(b"abc")

    monkeypatch.setattr(build.subprocess, "run", compile_setup)
    setup = build.build_setup(portable, "ISCC.exe")
    build.write_checksums([portable, setup])
    lines = (tmp_path / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines()
    assert len(lines) == 2 and lines[0].endswith("  " + portable.name)
    assert lines[1] == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad  " + setup.name
