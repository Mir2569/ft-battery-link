"""ファームウェア最新版の確認。

調査順序（仕様）: 公式API → 利用可能な公式公開情報 → 出典確認済みGitHub管理JSON。
公式API・公式公開情報の版取得手段は一次資料で未確認（保留）のため、
出典確認済みJSONのみが実動作経路。JSON形式: device, version, verified_at, source_url。

- 公式根拠なしに版を最新版として登録しない
- 情報不足・古い情報・未知形式・取得失敗は「確認できません」
- Discord自動収集、FWダウンロード・配布・書き込み、/ota アクセス禁止
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .version import parse_version

# 出典として許す公式ドメイン（naremotion.com のみ。調査で追加確認したら増やす）
OFFICIAL_HOSTS = {"naremotion.com", "www.naremotion.com"}

# verified_at がこの日数より古い場合は「古い情報」として拒否
MAX_AGE_DAYS = 30

STATE_VERIFIED = "verified"
STATE_CANNOT_VERIFY = "cannot_verify"


class RegistryFormatError(Exception):
    """レジストリJSONの形式が未知。"""

    def __init__(self, message: str, code: str = "") -> None:
        super().__init__(message)
        self.code = code


@dataclass
class RegistryEntry:
    device: str
    version: str
    verified_at: str
    source_url: str

    def parsed(self):
        return parse_version(self.version)


@dataclass
class FwResult:
    state: str  # verified | cannot_verify
    current: str | None
    latest: str | None = None
    verified_at: str | None = None
    source_url: str | None = None
    newer: bool | None = None
    reason: str = ""
    reason_code: str = ""


def load_registry(path: Path) -> list[RegistryEntry]:
    """{"schema_version":1,"entries":[...]} を読む。未知形式は RegistryFormatError。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise RegistryFormatError("読み込み失敗", "fw_reason_read_failed") from exc
    except (ValueError, RecursionError) as exc:
        raise RegistryFormatError("JSON不正", "fw_reason_invalid_json") from exc
    # bool は int のサブクラスなので schema_version=true を通さない
    schema = data.get("schema_version") if isinstance(data, dict) else None
    if type(schema) is not int or schema != 1:
        raise RegistryFormatError("schema_version=1 の形式のみ", "fw_reason_invalid_schema")
    entries = data.get("entries")
    if not isinstance(entries, list):
        raise RegistryFormatError("entries は配列", "fw_reason_invalid_entries")
    result: list[RegistryEntry] = []
    for e in entries:
        if not isinstance(e, dict):
            raise RegistryFormatError("entry はオブジェクト", "fw_reason_invalid_entry")
        if not all(isinstance(e.get(k), str) for k in ("device", "version", "verified_at", "source_url")):
            raise RegistryFormatError("entry の文字列フィールド不足", "fw_reason_missing_fields")
        result.append(RegistryEntry(e["device"], e["version"], e["verified_at"], e["source_url"]))
    return result


def _source_is_official(url: str) -> bool:
    """https のみ。ユーザー情報・非443ポートを拒否。ホストは許可リスト完全一致
    （fakeexample.com のような接尾辞偽装を通さない）。"""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme != "https":
        return False
    if parts.username is not None or parts.password is not None:
        return False
    if port is not None and port != 443:
        return False
    return parts.hostname in OFFICIAL_HOSTS


def _parse_verified_at(text: str) -> datetime | None:
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _to_utc(dt: datetime) -> datetime:
    """ timezone-aware UTC に正規化する。naive（タイムゾーン無し）は UTC とみなす。

    タイムゾーン付き ISO 8601（"…Z" / "…+09:00"）と naive 現在時刻の
    混在比較で TypeError にならないよう、比較前に両方を UTC 化する方法。
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _age_days(verified_utc: datetime, now_utc: datetime) -> float | None:
    """経過日数。未来日時は None（確認不可）。タイムゾーン付きの UTC 同士で比較する。"""
    age = now_utc - verified_utc
    if age.total_seconds() < 0:
        return None  # 未来の検証日時
    return age.total_seconds() / 86400


def check_firmware(
    current_version: str | None,
    registry_path: Path,
    device: str = "NareFace",
    now: datetime | None = None,
    max_age_days: int = MAX_AGE_DAYS,
) -> FwResult:
    """レジストリから確認済み最新版を判定する。"""
    # 現在時刻は UTC aware で扱う（verified_at のタイムゾーン混在を正規化する）
    try:
        now_utc = _to_utc(now or datetime.now(timezone.utc))
    except OverflowError:
        now_utc = datetime.now(timezone.utc)
    try:
        entries = load_registry(registry_path)
    except RegistryFormatError as exc:
        return FwResult(
            STATE_CANNOT_VERIFY,
            current_version,
            reason=str(exc),
            reason_code=exc.code,
        )

    candidates = [e for e in entries if e.device == device]
    if not candidates:
        return FwResult(
            STATE_CANNOT_VERIFY,
            current_version,
            reason="該当機器の登録なし",
            reason_code="fw_reason_no_entry",
        )
    if len({e.version for e in candidates}) > 1:
        # 同一機器に矛盾する複数登録は安全側に確認不可
        return FwResult(
            STATE_CANNOT_VERIFY,
            current_version,
            reason="登録情報が矛盾（複数版）",
            reason_code="fw_reason_conflicting_entries",
        )

    # 最新採用前の全候補を検証する（過去エントリの不正も見逃さない）
    for e in candidates:
        if not _source_is_official(e.source_url):
            return FwResult(
                STATE_CANNOT_VERIFY,
                current_version,
                reason="出典が公式ドメインでない",
                reason_code="fw_reason_unofficial_source",
            )
        if e.parsed() is None:
            return FwResult(
                STATE_CANNOT_VERIFY,
                current_version,
                reason="版形式が未知",
                reason_code="fw_reason_unknown_version",
            )
        verified = _parse_verified_at(e.verified_at)
        if verified is None:
            return FwResult(
                STATE_CANNOT_VERIFY,
                current_version,
                reason="確認日時が未知形式",
                reason_code="fw_reason_invalid_verified_at",
            )
        try:
            verified_utc = _to_utc(verified)
        except OverflowError:
            return FwResult(
                STATE_CANNOT_VERIFY,
                current_version,
                reason="確認日時が未知形式",
                reason_code="fw_reason_invalid_verified_at",
            )
        age = _age_days(verified_utc, now_utc)
        if age is None:
            return FwResult(
                STATE_CANNOT_VERIFY,
                current_version,
                reason="確認日時が未来または比較不能",
                reason_code="fw_reason_future_verified_at",
            )
        if age > max_age_days:
            return FwResult(
                STATE_CANNOT_VERIFY,
                current_version,
                reason="確認情報が古い",
                latest=e.version,
                verified_at=e.verified_at,
                source_url=e.source_url,
                reason_code="fw_reason_stale",
            )

    entry = candidates[-1]  # 全候補検証済みのうち最新登録を採用

    newer: bool | None = None
    if current_version is not None:
        from .version import is_newer
        newer = is_newer(entry.version, current_version)
        if newer is None:
            return FwResult(
                STATE_CANNOT_VERIFY,
                current_version,
                reason="現版の形式が未知",
                latest=entry.version,
                verified_at=entry.verified_at,
                source_url=entry.source_url,
                reason_code="fw_reason_unknown_current",
            )
    return FwResult(
        STATE_VERIFIED, current_version, entry.version, entry.verified_at, entry.source_url, newer
    )
