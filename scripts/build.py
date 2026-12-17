"""ビルド: Windows EXE（Python不要・onefile）→ ZIP → SHA256。

成果物は dist/ にローカル検証用として生成する。GitHub Releases 公開は行わない。
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def build() -> tuple[Path, str]:
    DIST.mkdir(exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--onefile",
            "--windowed",
            "--clean",
            "--noconfirm",
            "--name",
            "ft-battery-bridge",
            "--paths",
            str(ROOT / "src"),
            # FWレジストリを同梱（gui.py は package/data/fw_registry.json を読む）
            "--add-data",
            f"{ROOT / 'src' / 'ft_battery_bridge' / 'data'};ft_battery_bridge/data",
            str(ROOT / "run.py"),
        ],
        check=True,
    )
    exe = DIST / "ft-battery-bridge.exe"
    if not exe.exists():
        raise SystemExit("EXEが生成されませんでした")
    zip_path = DIST / "ft-battery-bridge.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(exe, arcname="ft-battery-bridge.exe")
    sha256 = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    (DIST / "SHA256SUMS.txt").write_text(
        f"{sha256}  ft-battery-bridge.zip\n", encoding="ascii"
    )
    return zip_path, sha256


if __name__ == "__main__":
    zip_path, sha = build()
    print(f"built: {zip_path}")
    print(f"sha256: {sha}")
