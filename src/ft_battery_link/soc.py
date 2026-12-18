"""機器ルートページ先頭からの残量・版・設定名(MDNS)の独立抽出。

2026-12-17 実測で先頭256バイト内に window.__SOC=99 と
window.__VER="1.0.4c" が存在する。各マーカーを同一GETの先頭から
独立に抽出し、版が欠落しても残量を表示できること。

- SOC は 0〜100 の整数のみ受け入れる
- 範囲外・非整数・欠落は None（不正値は表示しない）
- MDNS 設定名は文字列として抽出。マーカー欠落と空文字を区別する
  （欠落=None、空文字=""）。取得失敗や未対応を「消失」と断定しない
"""
from __future__ import annotations

import re

PREFIX_BYTES = 256

# ASCII数字のみ（\d は全角数字を受理するため [0-9]）。数字の直後に
# '.'・英数字・ '_' が続くものは小数（99.5）や不正識別子（50abc）として拒否する。
_SOC_RE = re.compile(
    r"(?<![A-Za-z0-9_$])window\.__SOC\s*=\s*([0-9]+)(?=(?:[ \t]*(?:[;<\r\n}]|$)))"
)
_VER_RE = re.compile(r'(?<![A-Za-z0-9_$])window\.__VER\s*=\s*"([^\x00-\x1f\x7f"]+)"')
_MDNS_RE = re.compile(r'(?<![A-Za-z0-9_$])window\.__MDNS\s*=\s*"([^\x00-\x1f\x7f"]*)"')


def _assignment(pattern: re.Pattern, text: str, strict: bool) -> re.Match | None:
    # 識別と表示で同じ代入を優先し、別の識別子に含まれた名前を読み飛ばす。
    for match in pattern.finditer(text):
        before = text[:match.start()].rstrip()
        after = text[match.end():].lstrip().lower()
        if (not before or before.endswith((">", ";", "{"))) and after.startswith((";", "</script>")):
            return match
    # 従来形式では区切りが読み取り範囲に収まらない場合も抽出する。
    return None if strict else pattern.search(text)


def validate_soc(value: int) -> int | None:
    """0〜100 の整数のみ返す。それ以外は None。"""
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100:
        return value
    return None


def extract(
    data: bytes,
    *,
    strict: bool = False,
    prefix_bytes: int = PREFIX_BYTES,
) -> tuple[int | None, str | None, str | None]:
    """先頭部分のバイト列から (残量, 版, MDNS設定名) を抽出。

    MDNS設定名: マーカー欠落は None、空文字の名前は "" を返す
    （欠落と「名前が空」は状態が異なるため区別する）。
    """
    # URLのない応答を識別するときは、識別子の一部や途中で切れた式を除く。
    text = data.decode("utf-8", errors="replace")

    soc: int | None = None
    m = _assignment(_SOC_RE, text, strict)
    # 取得上限で数字が終わる場合は、次の桁があるか確認できない。
    if m and not (len(data) == prefix_bytes and m.end(1) == len(text)):
        soc = validate_soc(int(m.group(1)))

    ver: str | None = None
    mv = _VER_RE.search(text)
    if mv:
        ver = mv.group(1)

    mdns: str | None = None
    mm = _assignment(_MDNS_RE, text, strict)
    if mm:
        mdns = mm.group(1)

    return soc, ver, mdns
