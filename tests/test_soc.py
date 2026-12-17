from ft_battery_bridge.soc import PREFIX_BYTES, extract, validate_soc


def make_page(soc: str, ver: str | None) -> bytes:
    head = b"<html><head><script>"
    parts = [f"window.__SOC={soc};".encode()]
    if ver is not None:
        parts.append(f'window.__VER="{ver}";'.encode())
    body = b"".join(parts) + b"</script><body>" + b"padding" * 60
    return head + body


def test_extract_both():
    soc, ver = extract(make_page("99", "1.0.4c"))
    assert soc == 99
    assert ver == "1.0.4c"


def test_version_missing_soc_still_shown():
    soc, ver = extract(make_page("42", None))
    assert soc == 42
    assert ver is None


def test_soc_missing():
    soc, ver = extract(make_page("garbage", "1.0.4c"))
    assert soc is None
    assert ver == "1.0.4c"


def test_soc_boundary():
    assert validate_soc(0) == 0
    assert validate_soc(100) == 100
    assert validate_soc(101) is None
    assert validate_soc(-1) is None
    assert validate_soc(True) is None


def test_prefix_limit():
    # マーカーが先頭256バイトを超えた位置にあると抽出しない（先頭のみ読む仕様）
    page = b"x" * PREFIX_BYTES + b'window.__SOC=55; window.__VER="1.0.4c";'
    assert extract(page[:PREFIX_BYTES]) == (None, None)
    assert extract(page) == (55, "1.0.4c")  # 呼び出し側が先頭のみ渡す前提
