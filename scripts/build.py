"""ビルド: Windows EXE（Python不要・onefile）→ ZIP → SHA256。

成果物は dist/ にローカル検証用として生成する。GitHub Releases 公開は行わない。
"""
from __future__ import annotations

import hashlib
from importlib.metadata import distribution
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
            "--clean",
            "--noconfirm",
            "ft-battery-bridge.spec",
        ],
        cwd=ROOT,
        check=True,
    )
    exe = DIST / "ft-battery-bridge.exe"
    if not exe.exists():
        raise SystemExit("EXEが生成されませんでした")
    zip_path = DIST / "ft-battery-bridge.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(exe, arcname=exe.name)
        for name in ("LICENSE", "docs/third_party_licenses.md"):
            z.write(ROOT / name, name)
        for package in ("pystray", "websockets", "pillow", "six", "pyinstaller"):
            dist = distribution(package)
            texts = [p for p in dist.files or () if ".dist-info/" in str(p)
                     and p.name.upper().startswith(("LICENSE", "COPYING"))]
            if not texts or (package == "pystray" and
                             not {"COPYING", "COPYING.LGPL"} <= {p.name for p in texts}):
                raise RuntimeError(f"{package} のライセンスが不足しています")
            for p in texts:
                z.write(dist.locate_file(p), f"licenses/{package}/{p.name}")
        # 置換用に pystray の未変更ソースを同梱する
        tray = distribution("pystray")
        sources = [p for p in tray.files or () if p.parts[0] == "pystray" and p.suffix == ".py"]
        if not {"__init__.py", "_win32.py", "_base.py"} <= {p.name for p in sources}:
            raise RuntimeError("トレイ用ソースが不足しています")
        for p in sources:
            z.write(tray.locate_file(p), f"lib/{p.as_posix()}")
    sha256 = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    (DIST / "SHA256SUMS.txt").write_text(
        f"{sha256}  ft-battery-bridge.zip\n", encoding="ascii"
    )
    return zip_path, sha256


if __name__ == "__main__":
    zip_path, sha = build()
    print(f"built: {zip_path}")
    print(f"sha256: {sha}")
