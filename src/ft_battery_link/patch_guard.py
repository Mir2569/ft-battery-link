"""既知バージョン確認・バックアップ・ハッシュ照合復元・未知版で停止の基礎処理。

XSOverlay へのローカルパッチ適用自体は Steam 規約・XSOverlay資料で許可が
明確でないため保留（docs/investigation.md）。本モジュールは現在の環境に
何も適用せず、将来の許可確定時の隔離検証用。バックアップは backups/ に
保存し、リポジトリに含めない。
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
import tempfile
from pathlib import Path

_HEX64_RE = re.compile(r"[0-9a-f]{64}")


class UnknownVersionError(Exception):
    """未知バージョンでは処理を停止する（仕様必須）。"""


class HashMismatchError(Exception):
    """バックアップのハッシュ照合失敗。復元しない。"""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def require_known_version(version: str, known_versions: list[str]) -> None:
    """既知バージョン一覧になければ UnknownVersionError（停止）。"""
    if isinstance(known_versions, (str, bytes)):
        raise TypeError("known_versions は文字列ではなく一覧で指定してください")
    if not isinstance(version, str) or not version or version not in known_versions:
        raise UnknownVersionError(f"未知バージョン {version}: 処理を停止")


def _unlink_force(path: Path) -> None:
    if path.exists():
        try:
            os.chmod(path, stat.S_IWRITE)
        except OSError:
            pass
    path.unlink(missing_ok=True)


def backup_file(source: Path, backups_dir: Path, version: str, known_versions: list[str]) -> Path:
    """既知版のみバックアップ。バックアップ名に元のSHA256を記録する。"""
    require_known_version(version, known_versions)
    digest = sha256_file(source)
    backups_dir.mkdir(parents=True, exist_ok=True)
    backup = backups_dir / f"{source.name}.bak.{digest}"
    if backup.exists() and sha256_file(backup) == digest:
        return backup
    with tempfile.NamedTemporaryFile(dir=backups_dir, delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        shutil.copyfile(source, staged)
        if sha256_file(staged) != digest:
            raise HashMismatchError("バックアップ作成中のハッシュ不一致")
        staged.replace(backup)
    finally:
        _unlink_force(staged)
    return backup


def restore_file(
    backup: Path,
    target: Path,
    expected_digest: str | None = None,
) -> Path:
    """バックアップ名に記録されたハッシュと内容を照合してから復元する。

    照合失敗は HashMismatchError（復元しない）。復元後のファイルも
    同じハッシュであることを検証する。
    """
    prefix = f"{target.name}.bak."
    if not backup.name.startswith(prefix):
        raise HashMismatchError("バックアップファイル名が対象と一致しません")
    name_digest = backup.name[len(prefix):]
    if not _HEX64_RE.fullmatch(name_digest):
        raise HashMismatchError("バックアップ名のハッシュ形式が不正です")
    if expected_digest is not None:
        if not _HEX64_RE.fullmatch(expected_digest) or name_digest != expected_digest:
            raise HashMismatchError("期待ハッシュとの照合失敗")
    actual = sha256_file(backup)
    if actual != name_digest:
        raise HashMismatchError("バックアップのハッシュ照合失敗")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        # Windows 読取専用属性が staged に移ると失敗時の unlink が妨げられるため copyfile を使う
        shutil.copyfile(backup, staged)
        if sha256_file(staged) != actual:
            raise HashMismatchError("復元前のハッシュ不一致")
        if target.exists():
            try:
                os.chmod(target, stat.S_IWRITE)
            except OSError:
                pass
        staged.replace(target)
    finally:
        _unlink_force(staged)
    if sha256_file(target) != actual:
        raise HashMismatchError("復元後のハッシュ不一致")
    return target
