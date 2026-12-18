from ft_battery_link.soc import PREFIX_BYTES, extract, validate_soc


def make_page(soc: str, ver: str | None, mdns: str | None = None) -> bytes:
    head = b"<html><head><script>"
    parts = [f"window.__SOC={soc};".encode()]
    if ver is not None:
        parts.append(f'window.__VER="{ver}";'.encode())
    if mdns is not None:
        parts.append(f'window.__MDNS="{mdns}";'.encode())
    body = b"".join(parts) + b"</script><body>" + b"padding" * 60
    return head + body


def test_extract_all():
    soc, ver, mdns = extract(make_page("99", "1.0.4c", "nareface.local"))
    assert soc == 99
    assert ver == "1.0.4c"
    assert mdns == "nareface.local"


def test_version_missing_soc_still_shown():
    soc, ver, mdns = extract(make_page("42", None, "nareface.local"))
    assert soc == 42
    assert ver is None
    assert mdns == "nareface.local"


def test_soc_missing():
    soc, ver, mdns = extract(make_page("garbage", "1.0.4c"))
    assert soc is None
    assert ver == "1.0.4c"
    assert mdns is None


def test_mdns_empty_vs_missing_distinguished():
    # 空名は ""、マーカー欠落は None（状態が異なるため区別する）
    _, _, empty = extract(make_page("99", None, ""))
    assert empty == ""
    _, _, missing = extract(make_page("99", None))
    assert missing is None


def test_soc_boundary():
    assert validate_soc(0) == 0
    assert validate_soc(100) == 100
    assert validate_soc(101) is None
    assert validate_soc(-1) is None
    assert validate_soc(True) is None


def test_prefix_limit():
    # マーカーが先頭256バイトを超えた位置にあると抽出しない（先頭のみ読む仕様）
    page = b" " * PREFIX_BYTES + b'window.__SOC=55; window.__VER="1.0.4c"; window.__MDNS="a.local";'
    assert extract(page[:PREFIX_BYTES]) == (None, None, None)
    assert extract(page) == (55, "1.0.4c", "a.local")  # 呼び出し側が先頭のみ渡す前提


def test_non_strict_boundaries_and_dynamic_prefix():
    assert extract(b"otherwindow.__SOC=50; http://nareface") == (None, None, None)
    assert extract(b"window.__SOC=1+2; http://nareface") == (None, None, None)
    assert extract(b"window.__SOC=50-10; http://nareface") == (None, None, None)
    assert extract(b'window.__VER="1.0\n4c"; http://nareface') == (None, None, None)
    # prefix_bytes < 256 指定時の末尾桁切れも拒否
    assert extract(b"window.__SOC=9", prefix_bytes=14) == (None, None, None)
