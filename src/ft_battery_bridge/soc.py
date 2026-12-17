"""機器ルートページ先頭からの残量・版の独立抽出。

2026-12-17 実測で先頭256バイト内に window.__SOC=99 と
window.__VER="1.0.4c" が存在する。両マーカーを同一GETの先頭から
独立に抽出し、版が欠落しても残量を表示できること。

- SOC は 0〜100 の整数のみ受け入れる
- 範囲外・非整数・欠落は None（不正値は表示しない）
"""
from __future__ import annotations

import re

PREFIX_BYTES = 256

_SOC_RE = re.compile(r"window\.__SOC\s*=\s*(\d+)")
_VER_RE = re.compile(r'window\.__VER\s*=\s*"([^"]+)"')


def validate_soc(value: int) -> int | None:
    """0〜100 の整数のみ返す。それ以外は None。"""
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100:
        return value
    return None


def extract(data: bytes) -> tuple[int | None, str | None]:
    """先頭部分のバイト列から (残量, 版) を抽出。欠落は None。"""
    text = data.decode("utf-8", errors="replace")

    soc: int | None = None
    m = _SOC_RE.search(text)
    if m:
        soc = validate_soc(int(m.group(1)))

    ver: str | None = None
    mv = _VER_RE.search(text)
    if mv:
        ver = mv.group(1)

    return soc, ver
