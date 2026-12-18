from ft_battery_link.version import compare, is_newer, parse_version


def test_parse_basic():
    assert parse_version("1.0.4c") == (1, 0, 4, "c")
    assert parse_version(" 1.0.4 ") == (1, 0, 4, "")


def test_spec_order():
    # 1.0.4 < 1.0.4b < 1.0.4c < 1.0.5
    assert compare("1.0.4", "1.0.4b") == -1
    assert compare("1.0.4b", "1.0.4c") == -1
    assert compare("1.0.4c", "1.0.5") == -1
    assert compare("1.0.4c", "1.0.4c") == 0
    assert compare("1.0.5", "1.0.4c") == 1


def test_invalid_forms():
    assert parse_version("1.0") is None
    assert parse_version("abc") is None
    assert parse_version("1.0.4C") is None  # 大文字は未知形式
    assert parse_version("1.0.4beta") is None
    assert parse_version("1.0.4alpha") is None
    assert parse_version("1.0.4rc") is None
    assert parse_version("1.0.4aa") is None
    assert compare("1.0.4", "unknown") is None
    assert is_newer("unknown", "1.0.4") is None


def test_is_newer():
    assert is_newer("1.0.5", "1.0.4c") is True
    assert is_newer("1.0.4b", "1.0.4c") is False
