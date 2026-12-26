"""ビルド: Windows EXE → ポータブルZIP・セットアップ → SHA256。

成果物は dist/ にローカル検証用として生成する。GitHub Releases 公開は行わない。
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import os
import shutil
import tempfile
from importlib.metadata import distribution
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
DRIVER_NAME = "ftbatterylink"
OPENVR_LICENSE_TEXT = """Copyright (c) 2015, Valve Corporation
All rights reserved.

Redistribution and use in source and binary forms, with or without modification,
are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
this list of conditions and the following disclaimer in the documentation and/or
other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its contributors
may be used to endorse or promote products derived from this software without
specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR
ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
"""


def _find_vcvars64() -> Path | None:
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


def build_openvr_driver(openvr_include: Path | None = None) -> Path | None:
    """OpenVR 仮想バッテリードライバーパッケージを dist/driver/ftbatterylink に生成する。"""
    poc_dir = ROOT / "poc" / "openvr_driver"
    src_pkg = poc_dir / "driver_package"
    src_cpp = poc_dir / "src" / f"driver_{DRIVER_NAME}.cpp"
    if not src_pkg.is_dir() or not src_cpp.is_file():
        return None

    out_dir = DIST / "driver" / DRIVER_NAME
    shutil.rmtree(out_dir, ignore_errors=True)
    bin_dir = out_dir / "bin" / "win64"
    dll_path = bin_dir / f"driver_{DRIVER_NAME}.dll"

    # パッケージ定義と自作アイコンを配置
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src_pkg, out_dir, dirs_exist_ok=True)
    icons_script = poc_dir / "generate_poc_icons.py"
    if icons_script.is_file():
        subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import importlib.util, pathlib; "
                    f"s=importlib.util.spec_from_file_location('g', r'{icons_script}'); "
                    "m=importlib.util.module_from_spec(s); s.loader.exec_module(m); "
                    f"m.generate_icons(pathlib.Path(r'{out_dir / 'resources' / 'icons'}'))"
                ),
            ],
            check=True,
        )

    include_dir = openvr_include or (
        Path(os.environ["OPENVR_INCLUDE_DIR"]) if os.environ.get("OPENVR_INCLUDE_DIR") else None
    )
    if include_dir and (include_dir / "openvr_driver.h").is_file():
        vcvars = _find_vcvars64()
        if vcvars is None:
            raise RuntimeError("Visual Studio (C++ x64) の vcvars64.bat が見つかりません")
        bin_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=DIST) as tmp:
            bat = Path(tmp) / "build_driver.bat"
            obj_path = Path(tmp) / f"driver_{DRIVER_NAME}.obj"
            bat.write_text(
                "@echo off\r\n"
                f'call "{vcvars}" >nul\r\n'
                "if errorlevel 1 exit /b 1\r\n"
                "cl /nologo /LD /EHsc /std:c++17 /O2 /W4 /utf-8 "
                "/DWIN32_LEAN_AND_MEAN /DNOMINMAX /D_CRT_SECURE_NO_WARNINGS "
                f'/I "{include_dir}" "{src_cpp}" /Fo:"{obj_path}" /Fe:"{dll_path}"\r\n',
                encoding="ascii",
            )
            subprocess.run(["cmd", "/c", str(bat)], check=True)
            for leftover in (
                bin_dir / f"driver_{DRIVER_NAME}.lib",
                bin_dir / f"driver_{DRIVER_NAME}.exp",
            ):
                leftover.unlink(missing_ok=True)
    return out_dir if dll_path.is_file() else None


def build_portable(driver_dir: Path | None = None) -> Path:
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
            if driver_dir is not None:
                driver_dll = driver_dir / "bin" / "win64" / f"driver_{DRIVER_NAME}.dll"
                if driver_dll.is_file():
                    for file_path in sorted(driver_dir.rglob("*")):
                        if file_path.is_file():
                            rel = file_path.relative_to(DIST).as_posix()
                            z.write(file_path, rel)
                    z.writestr("licenses/openvr/LICENSE", OPENVR_LICENSE_TEXT)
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


def verify_exe_archive(exe_path: Path) -> None:
    """単一 EXE 内部アーカイブ（CArchive / 埋め込み PYZ）から ImageMath 除外を検証する。"""
    from PyInstaller.archive.readers import CArchiveReader, PKG_ITEM_PYZ

    reader = CArchiveReader(str(exe_path))
    carchive_names = [name.replace("\\", "/").lower() for name in reader.toc]
    pyz_names: list[str] = []
    for name, entry in reader.toc.items():
        if entry[4] == PKG_ITEM_PYZ:
            pyz = reader.open_embedded_archive(name)
            pyz_names.extend(mod.lower() for mod in pyz.toc)

    # 検査の空振りを防ぐため、Pillow の必須コア要素が含まれることを先に確認する
    has_imaging_bin = any("pil/_imaging" in n or n.startswith("_imaging.") for n in carchive_names)
    has_pil_image = any(n == "pil.image" for n in pyz_names)
    if not (has_imaging_bin and has_pil_image):
        raise RuntimeError(
            "EXE archive verification failed: expected Pillow core entries not found "
            f"(imaging_bin={has_imaging_bin}, pil_image={has_pil_image})"
        )

    forbidden = sorted(
        {
            name
            for name in (*carchive_names, *pyz_names)
            if "imagemath" in name or "_imagingmath" in name
        }
    )
    if forbidden:
        raise RuntimeError(f"Forbidden Pillow ImageMath entry bundled in EXE: {forbidden}")


def write_checksums(files: list[Path]) -> None:
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files]
    (DIST / "SHA256SUMS.txt").write_text("".join(lines), encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--portable-only", action="store_true")
    parser.add_argument("--openvr-include", type=Path, default=None)
    parser.add_argument("--verify-exe", type=Path, default=None)
    args = parser.parse_args()
    if args.verify_exe is not None:
        verify_exe_archive(args.verify_exe)
        print(f"verified: {args.verify_exe}")
        raise SystemExit(0)
    compiler = shutil.which("ISCC.exe")
    if not args.portable_only and not compiler:
        parser.error("Inno Setup 6 の ISCC.exe を PATH に追加してください（ZIPのみは --portable-only）")
    driver_dir = None
    if args.openvr_include is not None or os.environ.get("OPENVR_INCLUDE_DIR"):
        driver_dir = build_openvr_driver(args.openvr_include)
        if driver_dir is None:
            raise SystemExit("OpenVR ドライバー DLL が生成されませんでした")
    files = [build_portable(driver_dir)]
    verify_exe_archive(DIST / "ft-battery-link.exe")
    if not args.portable_only:
        files.append(build_setup(files[0], compiler))
    write_checksums(files)
    for path in files:
        print(f"built: {path}")
