"""ビルド: Windows EXE → ポータブルZIP・セットアップ → SHA256。

成果物は dist/ にローカル検証用として生成する。GitHub Releases 公開は行わない。
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import shutil
import tempfile
from importlib.metadata import distribution
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def build_portable() -> Path:
    DIST.mkdir(exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--clean",
            "--noconfirm",
            "ft-battery-link.spec",
        ],
        cwd=ROOT,
        check=True,
    )
    exe = DIST / "ft-battery-link.exe"
    if not exe.exists():
        raise SystemExit("EXEが生成されませんでした")
    zip_path = DIST / "FT-Battery-Link-Portable.zip"
    with tempfile.NamedTemporaryFile(
        dir=DIST, prefix=".FT-Battery-Link-Portable.", suffix=".tmp", delete=False
    ) as stream:
        tmp_zip = Path(stream.name)
    try:
        with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as z:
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
        tmp_zip.replace(zip_path)
    finally:
        tmp_zip.unlink(missing_ok=True)
    return zip_path


def build_setup(portable: Path, compiler: str) -> Path:
    # アプリを起動せずに版を取得し、今回のZIPの内容だけを同梱する
    module = ast.parse((ROOT / "src/ft_battery_link/__init__.py").read_text(encoding="utf-8"))
    version = next(ast.literal_eval(node.value) for node in module.body
                   if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                   and node.targets[0].id == "__version__")
    with tempfile.TemporaryDirectory(dir=DIST) as temp:
        payload = Path(temp) / "payload"
        with zipfile.ZipFile(portable) as archive:
            archive.extractall(payload)
        # 表示用の案内に配布物と同一のMITライセンス原文を付ける
        license_text = (payload / "LICENSE").read_text(encoding="utf-8")
        for lang in ("ja", "en"):
            notice = (ROOT / f"scripts/notice.{lang}.txt").read_text(encoding="utf-8")
            (payload.parent / f"license.{lang}.txt").write_text(
                notice.rstrip() + "\n\n" + license_text, encoding="utf-8-sig"
            )
        subprocess.run([compiler, f"/DAppVersion={version}", f"/DPayload={payload}",
                        f"/O{temp}", str(ROOT / "scripts/setup.iss")], check=True)
        setup = DIST / "FT-Battery-Link-Setup.exe"
        (Path(temp) / setup.name).replace(setup)
    return setup


def write_checksums(files: list[Path]) -> None:
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files]
    (DIST / "SHA256SUMS.txt").write_text("".join(lines), encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--portable-only", action="store_true")
    args = parser.parse_args()
    compiler = shutil.which("ISCC.exe")
    if not args.portable_only and not compiler:
        parser.error("Inno Setup 6 の ISCC.exe を PATH に追加してください（ZIPのみは --portable-only）")
    files = [build_portable()]
    if not args.portable_only:
        files.append(build_setup(files[0], compiler))
    write_checksums(files)
    for path in files:
        print(f"built: {path}")
