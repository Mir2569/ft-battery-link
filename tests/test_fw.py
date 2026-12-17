import json
from datetime import datetime, timedelta

import pytest

from ft_battery_bridge.fw import STATE_CANNOT_VERIFY, STATE_VERIFIED, check_firmware, load_registry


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
