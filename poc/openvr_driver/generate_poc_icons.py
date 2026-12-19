"""SteamVR ドライバー向け 32x32 / 64x64 (@2x) 独自アイコン PNG 生成スクリプト（PoC用）。

本アプリの完全オリジナルアイコン（または FT シルエット）から、OpenVR Driver API 規約の
32x32 および 64x64 (@2x) PNG を生成する。第三者素材は一切使用しない。
XSOverlay の .device-icon::before は CSS mask として描画するため、透過背景に
白（alpha=255）のシルエットを描画する。
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

# 5x7 ビットマップフォント（"F" と "T" のみ・自作ドットパターン）
_GLYPH_F = [
    "11111",
    "10000",
    "11110",
    "10000",
    "10000",
    "10000",
    "10000",
]

_GLYPH_T = [
    "11111",
    "00100",
    "00100",
    "00100",
    "00100",
    "00100",
    "00100",
]


def _encode_png_rgba(width: int, height: int, pixels: bytearray) -> bytes:
    """Pillow に依存せず最小の RGBA PNG バイト列を生成する。"""
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)  # filter type 0
        raw.extend(pixels[y * stride : (y + 1) * stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), level=9))
        + chunk(b"IEND", b"")
    )


def _render_ft_icon(size: int, rgba: tuple[int, int, int, int]) -> bytes:
    """角丸枠内に「FT」シルエットを描いた RGBA PNG を生成する。"""
    pixels = bytearray(size * size * 4)

    def put(x: int, y: int) -> None:
        if 0 <= x < size and 0 <= y < size:
            idx = (y * size + x) * 4
            pixels[idx : idx + 4] = bytes(rgba)

    scale = max(1, size // 32)
    border = 2 * scale
    margin = 2 * scale

    # 外枠（角を少し落としたシルエット）
    for y in range(margin, size - margin):
        for x in range(margin, size - margin):
            on_edge = (
                x < margin + border
                or x >= size - margin - border
                or y < margin + border
                or y >= size - margin - border
            )
            corner = (x < margin + border and y < margin + border) or (
                x >= size - margin - border and y < margin + border
            ) or (
                x < margin + border and y >= size - margin - border
            ) or (
                x >= size - margin - border and y >= size - margin - border
            )
            if on_edge and not corner:
                put(x, y)

    # 中央に "F" と "T" を配置
    px_scale = 2 * scale
    start_y = (size - 7 * px_scale) // 2
    start_x_f = (size - 11 * px_scale) // 2
    start_x_t = start_x_f + 6 * px_scale

    for glyph, ox in ((_GLYPH_F, start_x_f), (_GLYPH_T, start_x_t)):
        for gy, row in enumerate(glyph):
            for gx, ch in enumerate(row):
                if ch == "1":
                    for dy in range(px_scale):
                        for dx in range(px_scale):
                            put(ox + gx * px_scale + dx, start_y + gy * px_scale + dy)

    return _encode_png_rgba(size, size, pixels)


def generate_empty_rendermodel(rendermodel_dir: Path) -> list[Path]:
    """SteamVR がデフォルトの 3D メッシュへフォールバックしないよう、面積ゼロの不可視モデルを生成する。"""
    rendermodel_dir.mkdir(parents=True, exist_ok=True)
    stem = rendermodel_dir.name
    obj_path = rendermodel_dir / f"{stem}.obj"
    mtl_path = rendermodel_dir / f"{stem}.mtl"
    tga_path = rendermodel_dir / f"{stem}.tga"

    mtl_path.write_text(
        f"newmtl empty\nKd 0.0 0.0 0.0\nd 0.0\nTr 1.0\nmap_Kd {stem}.tga\n",
        encoding="ascii",
    )
    obj_path.write_text(
        f"mtllib {stem}.mtl\nusemtl empty\n"
        "v 0.0 0.0 0.0\nv 0.0 0.0 0.0\nv 0.0 0.0 0.0\n"
        "vt 0.0 0.0\nvn 0.0 1.0 0.0\n"
        "f 1/1/1 2/1/1 3/1/1\n",
        encoding="ascii",
    )
    # 2x2 非圧縮 32-bit BGRA 完全透明 TGA
    tga_header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, 2, 2, 32, 8)
    tga_path.write_bytes(tga_header + (b"\x00\x00\x00\x00" * 4))
    return [obj_path, mtl_path, tga_path]


def generate_icons(icons_dir: Path) -> list[Path]:
    """SteamVR 規約の 32x32 と 64x64(@2x) の ready / alert / off アイコンおよび不可視モデルを生成する。"""
    icons_dir.mkdir(parents=True, exist_ok=True)
    specs = {
        "ft_ready": (255, 255, 255, 255),
        "ft_alert": (255, 96, 96, 255),
        "ft_off": (160, 160, 160, 160),
    }
    created: list[Path] = []
    for stem, color in specs.items():
        for suffix, size in (("", 32), ("@2x", 64)):
            out = icons_dir / f"{stem}{suffix}.png"
            out.write_bytes(_render_ft_icon(size, color))
            created.append(out)
    # resources/icons の親が resources の場合は不可視レンダーモデルも同時に生成する
    if icons_dir.name == "icons":
        generate_empty_rendermodel(icons_dir.parent / "rendermodels" / "ftbatterylink_ft")
    return created


if __name__ == "__main__":
    target = Path(__file__).resolve().parent / "driver_package" / "resources" / "icons"
    files = generate_icons(target)
    for f in files:
        print(f"generated: {f}")
