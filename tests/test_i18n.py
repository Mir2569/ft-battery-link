from ft_battery_bridge.i18n import STRINGS, t


def test_ja_en_key_parity():
    assert set(STRINGS["ja"].keys()) == set(STRINGS["en"].keys())


def test_t_formats():
    assert t("ja", "notify_battery_low", level=20) == "ナレトラ 残量 20% 以下"
    assert t("en", "notify_battery_low", level=10) == "NareTra battery at or below 10%"
    # 未知キーは日本語フォールバック
    assert t("en", "unknown_key") == "unknown_key"
