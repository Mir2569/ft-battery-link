import json
from datetime import datetime, timedelta

import pytest

from ft_battery_link.fw import STATE_CANNOT_VERIFY, STATE_VERIFIED, check_firmware, load_registry
from ft_battery_link.i18n import STRINGS


def write_registry(tmp_path, entries, schema=1):
    p = tmp_path / "fw_registry.json"
    p.write_text(
        json.dumps({"schema_version": schema, "entries": entries}, ensure_ascii=False),
        encoding="utf-8",
    )
    return p


NOW = datetime(2026, 12, 17, 12, 0, 0)


def _reg(tmp_path, entries, schema=1):
    return write_registry(tmp_path, entries, schema)


@pytest.mark.parametrize("suffix", ["Z", "+09:00"])
def test_timezone_and_duplicate_validation(tmp_path, suffix):
    row = dict(device="NareFace", version="1.0.5",
               verified_at="2026-12-16T10:00:00" + suffix,
               source_url="https://www.naremotion.com/updates")

    def check(rows, schema=1):
        return check_firmware("1.0.4c", _reg(tmp_path, rows, schema), now=NOW).state

    assert check([row]) == STATE_VERIFIED
    assert check([row], True) == STATE_CANNOT_VERIFY
    assert check([dict(row, verified_at="bad"), row]) == STATE_CANNOT_VERIFY


def test_verified_and_newer(tmp_path):
    reg = _reg(tmp_path, [
        {
            "device": "NareFace",
            "version": "1.0.5",
            "verified_at": "2026-12-16T10:00:00",
            "source_url": "https://www.naremotion.com/updates",
        }
    ])
    r = check_firmware("1.0.4c", reg, now=NOW)
    assert r.state == STATE_VERIFIED
    assert r.latest == "1.0.5"
    assert r.newer is True


def test_verified_not_newer(tmp_path):
    reg = _reg(tmp_path, [
        {
            "device": "NareFace",
            "version": "1.0.4c",
            "verified_at": "2026-12-16T10:00:00",
            "source_url": "https://www.naremotion.com/updates",
        }
    ])
    r = check_firmware("1.0.4c", reg, now=NOW)
    assert r.state == STATE_VERIFIED
    assert r.newer is False


def test_no_entry_cannot_verify(tmp_path):
    reg = _reg(tmp_path, [])
    r = check_firmware("1.0.4c", reg, now=NOW)
    assert r.state == STATE_CANNOT_VERIFY
    assert r.latest is None


def test_non_official_source_rejected(tmp_path):
    # 公式根拠なしに版を最新版として登録しない
    reg = _reg(tmp_path, [
        {
            "device": "NareFace",
            "version": "1.0.4c",
            "verified_at": "2026-12-16T10:00:00",
            "source_url": "https://github.com/someone/notes",
        }
    ])
    r = check_firmware("1.0.4c", reg, now=NOW)
    assert r.state == STATE_CANNOT_VERIFY


def test_stale_info_cannot_verify(tmp_path):
    reg = _reg(tmp_path, [
        {
            "device": "NareFace",
            "version": "1.0.5",
            "verified_at": (NOW - timedelta(days=31)).isoformat(),
            "source_url": "https://www.naremotion.com/updates",
        }
    ])
    r = check_firmware("1.0.4c", reg, now=NOW)
    assert r.state == STATE_CANNOT_VERIFY
    assert "古い" in r.reason


def test_unknown_format_cannot_verify(tmp_path):
    reg = _reg(tmp_path, [{"device": "NareFace", "version": "latest!!", "verified_at": "x", "source_url": "https://www.naremotion.com/u"}])
    r = check_firmware("1.0.4c", reg, now=NOW)
    assert r.state == STATE_CANNOT_VERIFY


def test_schema_invalid(tmp_path):
    reg = _reg(tmp_path, [], schema=2)
    r = check_firmware("1.0.4c", reg, now=NOW)
    assert r.state == STATE_CANNOT_VERIFY
    with pytest.raises(Exception):
        load_registry(_reg(tmp_path, [], schema=2))


def test_current_version_unknown(tmp_path):
    reg = _reg(tmp_path, [
        {
            "device": "NareFace",
            "version": "1.0.5",
            "verified_at": "2026-12-16T10:00:00",
            "source_url": "https://www.naremotion.com/updates",
        }
    ])
    r = check_firmware("weird", reg, now=NOW)
    assert r.state == STATE_CANNOT_VERIFY
    assert r.reason_code == "fw_reason_unknown_current"


def test_all_failure_paths_provide_localized_reason_codes(tmp_path):
    missing = tmp_path / "missing.json"
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{", encoding="utf-8")
    valid_row = {
        "device": "NareFace",
        "version": "1.0.5",
        "verified_at": "2026-12-16T10:00:00",
        "source_url": "https://www.naremotion.com/updates",
    }

    cases = [
        (check_firmware("1.0.4c", missing, now=NOW), "fw_reason_read_failed"),
        (check_firmware("1.0.4c", bad_json, now=NOW), "fw_reason_invalid_json"),
        (check_firmware("1.0.4c", _reg(tmp_path, [], schema=2), now=NOW), "fw_reason_invalid_schema"),
        (check_firmware("1.0.4c", _reg(tmp_path, "not-a-list"), now=NOW), "fw_reason_invalid_entries"),
        (check_firmware("1.0.4c", _reg(tmp_path, ["bad"]), now=NOW), "fw_reason_invalid_entry"),
        (check_firmware("1.0.4c", _reg(tmp_path, [{"device": "NareFace"}]), now=NOW), "fw_reason_missing_fields"),
        (check_firmware("1.0.4c", _reg(tmp_path, []), now=NOW), "fw_reason_no_entry"),
        (
            check_firmware(
                "1.0.4c",
                _reg(tmp_path, [valid_row, {**valid_row, "version": "1.0.6"}]),
                now=NOW,
            ),
            "fw_reason_conflicting_entries",
        ),
        (
            check_firmware(
                "1.0.4c",
                _reg(tmp_path, [{**valid_row, "source_url": "https://example.com/fw"}]),
                now=NOW,
            ),
            "fw_reason_unofficial_source",
        ),
        (
            check_firmware(
                "1.0.4c",
                _reg(tmp_path, [{**valid_row, "version": "bad!"}]),
                now=NOW,
            ),
            "fw_reason_unknown_version",
        ),
        (
            check_firmware(
                "1.0.4c",
                _reg(tmp_path, [{**valid_row, "verified_at": "not-a-date"}]),
                now=NOW,
            ),
            "fw_reason_invalid_verified_at",
        ),
        (
            check_firmware(
                "1.0.4c",
                _reg(tmp_path, [{**valid_row, "verified_at": (NOW + timedelta(days=2)).isoformat()}]),
                now=NOW,
            ),
            "fw_reason_future_verified_at",
        ),
        (
            check_firmware(
                "1.0.4c",
                _reg(tmp_path, [{**valid_row, "verified_at": (NOW - timedelta(days=31)).isoformat()}]),
                now=NOW,
            ),
            "fw_reason_stale",
        ),
        (check_firmware("weird", _reg(tmp_path, [valid_row]), now=NOW), "fw_reason_unknown_current"),
    ]

    for result, expected_code in cases:
        assert result.state == STATE_CANNOT_VERIFY
        assert result.reason_code == expected_code
        assert expected_code in STRINGS["ja"]
        assert expected_code in STRINGS["en"]


def test_extreme_timezone_overflow_and_bom_registry(tmp_path):
    overflow_reg = _reg(tmp_path, [{
        "device": "NareFace",
        "version": "1.0.5",
        "verified_at": "0001-01-01T00:00:00+09:00",
        "source_url": "https://www.naremotion.com/updates",
    }])
    res = check_firmware("1.0.4c", overflow_reg, now=NOW)
    assert res.state == STATE_CANNOT_VERIFY
    assert res.reason_code == "fw_reason_invalid_verified_at"

    bom_path = tmp_path / "bom_registry.json"
    bom_path.write_text(
        json.dumps({
            "schema_version": 1,
            "entries": [{
                "device": "NareFace",
                "version": "1.0.5",
                "verified_at": "2026-12-16T10:00:00",
                "source_url": "https://www.naremotion.com/updates",
            }],
        }),
        encoding="utf-8-sig",
    )
    assert check_firmware("1.0.4c", bom_path, now=NOW).state == STATE_VERIFIED


def test_bundled_registry_official_source_spoofs_and_no_current_version(tmp_path):
    from ft_battery_link import gui

    bundled = check_firmware("1.0.4c", gui.REGISTRY_DEFAULT, now=NOW)
    assert bundled.state == STATE_CANNOT_VERIFY
    assert bundled.reason_code == "fw_reason_no_entry"

    for bad_url in (
        "http://www.naremotion.com/updates",
        "https://user@naremotion.com/updates",
        "https://naremotion.com:8443/updates",
        "https://fakenaremotion.com/updates",
        "https://evil.naremotion.com/updates",
    ):
        reg = _reg(tmp_path, [{
            "device": "NareFace",
            "version": "1.0.5",
            "verified_at": "2026-12-16T10:00:00",
            "source_url": bad_url,
        }])
        res = check_firmware("1.0.4c", reg, now=NOW)
        assert res.state == STATE_CANNOT_VERIFY
        assert res.reason_code == "fw_reason_unofficial_source"

    valid_reg = _reg(tmp_path, [{
        "device": "NareFace",
        "version": "1.0.5",
        "verified_at": "2026-12-16T10:00:00",
        "source_url": "https://www.naremotion.com/updates",
    }])
    res_none = check_firmware(None, valid_reg, now=NOW)
    assert res_none.state == STATE_VERIFIED and res_none.newer is None
