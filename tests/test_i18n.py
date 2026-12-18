import string

from ft_battery_link.i18n import STRINGS, t


def test_ja_en_key_and_placeholder_parity():
    assert set(STRINGS["ja"].keys()) == set(STRINGS["en"].keys())
    formatter = string.Formatter()
    for key in STRINGS["ja"]:
        ja_fields = {name for _, name, _, _ in formatter.parse(STRINGS["ja"][key]) if name is not None}
        en_fields = {name for _, name, _, _ in formatter.parse(STRINGS["en"][key]) if name is not None}
        assert ja_fields == en_fields, f"placeholder mismatch for {key}"


def test_t_formats():
    assert t("ja", "notify_battery_low", level=20) == "ナレトラ 残量 20% 以下"
    assert t("en", "notify_battery_low", level=10) == "NareTra battery at or below 10%"
    # 未知キーは日本語フォールバック
    assert t("en", "unknown_key") == "unknown_key"
