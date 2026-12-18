"""オリジナルアイコン描画とアセット生成。

アプリアイコン・ウィンドウアイコン・動的残量トレイアイコンを
Pillow の幾何学描画のみで生成する（汎用「顔＋バッテリー」デザイン・第三者素材は不使用）。
"""
from __future__ import annotations

import base64
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
ICO_SIZES: tuple[int, ...] = (256, 128, 64, 48, 32, 24, 16)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# カラーパレット（モダンダークスレート基調）
BG_TOP = (15, 23, 42, 255)            # #0F172A
BG_BOTTOM = (30, 41, 59, 255)         # #1E293B
BORDER_OUTER = (51, 65, 85, 255)      # #334155
ACCENT_CYAN = (56, 189, 248, 255)     # #38BDF8
FACE_LIGHT = (248, 250, 252, 255)     # #F8FAFC
BATTERY_FRAME = (226, 232, 240, 255)  # #E2E8F0
BATTERY_INNER_BG = (11, 18, 32, 255)  # #0B1220

COLOR_NONE = (100, 116, 139)  # #64748B
COLOR_LOW = (239, 68, 68)     # #EF4444
COLOR_MID = (245, 158, 11)    # #F59E0B
COLOR_HIGH = (34, 197, 94)    # #22C55E


def asset_path(name: str) -> Path:
    """パッケージ同梱アセットのパスを返す。"""
    return ASSETS_DIR / name


def load_app_icon_png(path: Path | None = None) -> bytes | None:
    """アプリアイコン PNG バイト列を読み込む。存在しない・不正形式時は None。"""
    try:
        target = Path(path) if path is not None else asset_path("app_icon.png")
        data = target.read_bytes()
    except (OSError, TypeError, ValueError):
        return None
    if not data.startswith(PNG_SIGNATURE):
        return None
    return data


def load_app_icon_base64(path: Path | None = None) -> str | None:
    """アプリアイコン PNG を raw Base64 文字列（data URI 接頭辞なし）で返す。"""
    data = load_app_icon_png(path)
    if data is None:
        return None
    return base64.b64encode(data).decode("ascii")


def soc_color(soc: int | None) -> tuple[int, int, int]:
    """バッテリー残量に応じたRGBカラーを返す。"""
    if soc is None:
        return COLOR_NONE
    if soc <= 20:
        return COLOR_LOW
    if soc <= 49:
        return COLOR_MID
    return COLOR_HIGH


def _lerp_color(
    c1: tuple[int, int, int, int],
    c2: tuple[int, int, int, int],
    t: float,
) -> tuple[int, int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * t)),
        int(round(c1[1] + (c2[1] - c1[1]) * t)),
        int(round(c1[2] + (c2[2] - c1[2]) * t)),
        int(round(c1[3] + (c2[3] - c1[3]) * t)),
    )


def _draw_rounded_background(work: int) -> Image.Image:
    """角丸スクワークル＋縦グラデーションの背景画像を生成する。"""
    pad = max(2, int(round(work * 0.03)))
    rect = (pad, pad, work - pad - 1, work - pad - 1)
    radius = max(8, int(round(work * 0.22)))

    grad = Image.new("RGBA", (work, work), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    span = max(1, rect[3] - rect[1])
    for y in range(rect[1], rect[3] + 1):
        ratio = (y - rect[1]) / span
        gdraw.line([(rect[0], y), (rect[2], y)], fill=_lerp_color(BG_TOP, BG_BOTTOM, ratio))

    mask = Image.new("L", (work, work), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle(rect, radius=radius, fill=255)

    canvas = Image.new("RGBA", (work, work), (0, 0, 0, 0))
    canvas.paste(grad, (0, 0), mask)

    draw = ImageDraw.Draw(canvas)
    stroke_w = max(2, int(round(work * 0.025)))
    draw.rounded_rectangle(rect, radius=radius, outline=BORDER_OUTER, width=stroke_w)

    # 内側エッジに透明合成で微細なシアンハイライトを乗せる
    overlay = Image.new("RGBA", (work, work), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    hi_pad = pad + stroke_w + max(1, int(round(work * 0.015)))
    odraw.rounded_rectangle(
        (hi_pad, hi_pad, work - hi_pad - 1, work - hi_pad - 1),
        radius=max(6, radius - stroke_w),
        outline=(56, 189, 248, 70),
        width=max(1, stroke_w // 2),
    )
    return Image.alpha_composite(canvas, overlay)


def _draw_tracking_corners(
    img: Image.Image,
    left: int,
    top: int,
    right: int,
    bottom: int,
    arm: int,
    width: int,
) -> Image.Image:
    """顔周囲の4隅トラッキングコーナーガイド（┌ ┐ └ ┘）を描く。"""
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    color = (56, 189, 248, 195)
    # 左上 / 右上 / 左下 / 右下
    d.line([(left, top + arm), (left, top), (left + arm, top)], fill=color, width=width, joint="curve")
    d.line([(right - arm, top), (right, top), (right, top + arm)], fill=color, width=width, joint="curve")
    d.line([(left, bottom - arm), (left, bottom), (left + arm, bottom)], fill=color, width=width, joint="curve")
    d.line([(right - arm, bottom), (right, bottom), (right, bottom - arm)], fill=color, width=width, joint="curve")
    return Image.alpha_composite(img, overlay)


def render_app_icon(size: int = 256) -> Image.Image:
    """オリジナル「顔（フェイストラッキング）＋バッテリー」アプリアイコン（RGBA）を描画する。"""
    if size <= 0:
        raise ValueError("size は正の整数を指定してください")
    work = max(size * 4, 256)
    img = _draw_rounded_background(work)
    small = size <= 32

    # 1. 上〜中央部: フェイストラッキング顔モチーフ
    if not small:
        img = _draw_tracking_corners(
            img,
            left=int(round(work * 0.165)),
            top=int(round(work * 0.135)),
            right=int(round(work * 0.835)),
            bottom=int(round(work * 0.555)),
            arm=max(6, int(round(work * 0.085))),
            width=max(2, int(round(work * 0.024))),
        )

    draw = ImageDraw.Draw(img)
    cx = work // 2

    # 左右の目（白/スレート外円＋シアン瞳）
    eye_dx = int(round(work * (0.165 if small else 0.155)))
    eye_y = int(round(work * (0.295 if small else 0.285)))
    eye_rx = max(4, int(round(work * (0.075 if small else 0.068))))
    eye_ry = max(4, int(round(work * (0.082 if small else 0.075))))
    pupil_r = max(2, int(round(eye_rx * 0.52)))

    for sign in (-1, 1):
        ex = cx + sign * eye_dx
        draw.ellipse((ex - eye_rx, eye_y - eye_ry, ex + eye_rx, eye_y + eye_ry), fill=FACE_LIGHT)
        draw.ellipse((ex - pupil_r, eye_y - pupil_r, ex + pupil_r, eye_y + pupil_r), fill=ACCENT_CYAN)

    # 笑顔の口カーブ
    mouth_w = int(round(work * (0.23 if small else 0.22)))
    mouth_h = int(round(work * (0.12 if small else 0.11)))
    mouth_cy = int(round(work * (0.395 if small else 0.390)))
    mouth_stroke = max(3, int(round(work * (0.044 if small else 0.036))))
    draw.arc(
        (cx - mouth_w // 2, mouth_cy - mouth_h // 2, cx + mouth_w // 2, mouth_cy + mouth_h // 2),
        start=18,
        end=162,
        fill=ACCENT_CYAN if small else BATTERY_FRAME,
        width=mouth_stroke,
    )

    # 頬の小さなトラッキング・ランドマーク点（中・大サイズ）
    if not small:
        dot_r = max(2, int(round(work * 0.017)))
        dot_y = int(round(work * 0.405))
        for sign in (-1, 1):
            dx = cx + sign * int(round(work * 0.245))
            draw.ellipse((dx - dot_r, dot_y - dot_r, dx + dot_r, dot_y + dot_r), fill=ACCENT_CYAN)

    # 2. 下部: 横型バッテリー（外枠＋右端端子キャップ＋3段チャージバー）
    stroke = max(3, int(round(work * (0.044 if small else 0.036))))
    body_left = int(round(work * 0.175))
    body_right = int(round(work * 0.775))
    body_top = int(round(work * (0.585 if small else 0.615)))
    body_bottom = int(round(work * (0.855 if small else 0.845)))
    body_radius = max(5, int(round(work * 0.055)))

    cap_w = max(4, int(round(work * 0.055)))
    cap_h = max(6, int(round((body_bottom - body_top) * 0.46)))
    cap_top = (body_top + body_bottom - cap_h) // 2
    cap_left = body_right - max(2, stroke // 2)
    cap_right = body_right + cap_w
    cap_radius = max(2, int(round(work * 0.022)))
    draw.rounded_rectangle(
        (cap_left, cap_top, cap_right, cap_top + cap_h),
        radius=cap_radius,
        fill=BATTERY_FRAME,
    )

    draw.rounded_rectangle(
        (body_left, body_top, body_right, body_bottom),
        radius=body_radius,
        fill=BATTERY_INNER_BG,
        outline=BATTERY_FRAME,
        width=stroke,
    )

    inner_margin = stroke + max(3, int(round(work * 0.026)))
    bar_left = body_left + inner_margin
    bar_right = body_right - inner_margin
    bar_top = body_top + inner_margin
    bar_bottom = body_bottom - inner_margin
    gap = max(2, int(round(work * 0.022)))
    total_w = bar_right - bar_left
    seg_w = max(4, (total_w - gap * 2) // 3)
    seg_radius = max(2, int(round(work * 0.020)))

    seg_colors = (
        (34, 197, 94, 255),   # 左: エメラルド
        (16, 185, 129, 255),  # 中: ティール
        (56, 189, 248, 255),  # 右: シアン
    )
    for idx, color in enumerate(seg_colors):
        x0 = bar_left + idx * (seg_w + gap)
        x1 = bar_right if idx == 2 else (x0 + seg_w)
        draw.rounded_rectangle((x0, bar_top, x1, bar_bottom), radius=seg_radius, fill=color)

    if img.size != (size, size):
        img = img.resize((size, size), Image.Resampling.LANCZOS)
    return img


def render_tray_icon(soc: int | None, size: int = 64) -> Image.Image:
    """動的残量トレイアイコン（RGBA）を描画する。

    上部にミニマルな顔モチーフ、下部に横型バッテリーを配置する。
    `soc` が 100 の場合でも、バッテリー外枠・顔領域・端子領域へ充填色が
    はみ出さないように内側領域のみで描画する。
    """
    if size <= 0:
        raise ValueError("size は正の整数を指定してください")

    work = max(size * 4, 256)
    img = _draw_rounded_background(work)
    draw = ImageDraw.Draw(img)
    cx = work // 2

    # 1. 上部: ミニマル顔要素（目ドット＋笑顔アーク）
    eye_dx = int(round(work * 0.155))
    eye_y = int(round(work * 0.265))
    eye_r = max(3, int(round(work * 0.055)))
    for sign in (-1, 1):
        ex = cx + sign * eye_dx
        draw.ellipse((ex - eye_r, eye_y - eye_r, ex + eye_r, eye_y + eye_r), fill=FACE_LIGHT)

    smile_w = int(round(work * 0.22))
    smile_h = int(round(work * 0.11))
    smile_y = int(round(work * 0.355))
    smile_stroke = max(3, int(round(work * 0.038)))
    draw.arc(
        (cx - smile_w // 2, smile_y - smile_h // 2, cx + smile_w // 2, smile_y + smile_h // 2),
        start=18,
        end=162,
        fill=ACCENT_CYAN,
        width=smile_stroke,
    )

    # 2. 下半分: 横型バッテリー（枠＋右端端子キャップ＋左→右充填バー）
    stroke = max(4, int(round(work * 0.048)))
    body_left = int(round(work * 0.135))
    body_right = int(round(work * 0.795))
    body_top = int(round(work * 0.515))
    body_bottom = int(round(work * 0.845))
    body_radius = max(5, int(round(work * 0.055)))

    outline_color = (*COLOR_LOW, 255) if soc == 0 else BATTERY_FRAME

    cap_w = max(4, int(round(work * 0.068)))
    cap_h = max(6, int(round((body_bottom - body_top) * 0.46)))
    cap_top = (body_top + body_bottom - cap_h) // 2
    cap_left = body_right - max(2, stroke // 2)
    cap_right = body_right + cap_w
    cap_radius = max(2, int(round(work * 0.022)))
    draw.rounded_rectangle(
        (cap_left, cap_top, cap_right, cap_top + cap_h),
        radius=cap_radius,
        fill=outline_color,
    )

    draw.rounded_rectangle(
        (body_left, body_top, body_right, body_bottom),
        radius=body_radius,
        fill=BATTERY_INNER_BG,
        outline=outline_color,
        width=stroke,
    )

    # 内部充填領域（外枠から明確なマージンを取り、上側・右側へのはみ出しを防ぐ）
    inner_margin = stroke + max(4, int(round(work * 0.032)))
    fill_left = body_left + inner_margin
    fill_right = body_right - inner_margin
    fill_top = body_top + inner_margin
    fill_bottom = body_bottom - inner_margin
    inner_w = fill_right - fill_left

    if soc is None:
        mid_y = (fill_top + fill_bottom) // 2
        dash_h = max(3, int(round(work * 0.038)))
        dash_pad = int(round(inner_w * 0.22))
        draw.rounded_rectangle(
            (fill_left + dash_pad, mid_y - dash_h // 2, fill_right - dash_pad, mid_y + dash_h // 2),
            radius=max(2, dash_h // 2),
            fill=(*COLOR_NONE, 255),
        )
    else:
        clamped = max(0, min(100, int(soc)))
        if clamped > 0:
            bar_w = max(max(4, int(round(work * 0.04))), int(round(inner_w * (clamped / 100.0))))
            bar_right = min(fill_right, fill_left + bar_w)
            fill_rgb = soc_color(clamped)
            bar_radius = max(2, int(round(work * 0.022)))
            draw.rounded_rectangle(
                (fill_left, fill_top, bar_right, fill_bottom),
                radius=bar_radius,
                fill=(*fill_rgb, 255),
            )

    if img.size != (size, size):
        img = img.resize((size, size), Image.Resampling.LANCZOS)
    return img


def save_icon_assets(
    assets_dir: Path | None = None,
    ico_sizes: Sequence[int] = ICO_SIZES,
) -> tuple[Path, Path]:
    """app_icon.ico（マルチサイズ）と app_icon.png（256x256）を書き出す。"""
    target_dir = assets_dir or ASSETS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    ordered = sorted({int(s) for s in ico_sizes if s > 0}, reverse=True)
    if not ordered:
        raise ValueError("ico_sizes には1つ以上の正のサイズを指定してください")

    rendered = [render_app_icon(s) for s in ordered]
    png_path = target_dir / "app_icon.png"
    ico_path = target_dir / "app_icon.ico"

    rendered[0].save(png_path, format="PNG")
    rendered[0].save(
        ico_path,
        format="ICO",
        append_images=rendered[1:],
    )
    return ico_path, png_path
