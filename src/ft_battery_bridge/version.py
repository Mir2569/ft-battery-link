"""ファームウェア版の解析と比較。

仕様上の順序: 1.0.4 < 1.0.4b < 1.0.4c < 1.0.5
（数字部分を優先比較し、同一ならアルファベット接尾辞が本体より後）。
解析できない形式は None を返し「未知形式」として扱う。
"""
from __future__ import annotations

import re

# ASCII数字のみ（\d は全角数字を受理するため [0-9]）。先頭ゼロ禁止、
# 各数値は6桁まで（極端に長い数値の負荷防止）、接尾辞は小文字字母。
# 実機では window.__VER が前後空白付きで現れるため、まず前後空白を除き、
# fullmatch で残った余分文字・内部空白・不正形式を拒否する。
_VERSION_RE = re.compile(
    r"(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})([a-z]*)"
)

VersionTuple = tuple[int, int, int, str]


def parse_version(text: str) -> VersionTuple | None:
    """"1.0.4c" -> (1, 0, 4, "c")。前後空白は除く。不正形式（先頭ゼロ・全角・
    内部空白・余分文字等）は None。"""
    if not isinstance(text, str):
        return None
    m = _VERSION_RE.fullmatch(text.strip())
    if m is None:
        return None
    major, minor, patch, suffix = m.groups()
    return int(major), int(minor), int(patch), suffix


def compare(a: str, b: str) -> int | None:
    """a<b なら -1、a==b なら 0、a>b なら 1。いずれか不正なら None。"""
    va, vb = parse_version(a), parse_version(b)
    if va is None or vb is None:
        return None
    if va < vb:
        return -1
    if va > vb:
        return 1
    return 0


def is_newer(candidate: str, current: str) -> bool | None:
    """candidate が current より新しいか。判定不能なら None。"""
    result = compare(candidate, current)
    return None if result is None else result > 0
