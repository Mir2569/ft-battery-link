"""既知バージョン確認・バックアップ・ハッシュ照合復元・未知版で停止の基礎処理。

XSOverlay へのローカルパッチ適用自体は Steam 規約・XSOverlay資料で許可が
明確でないため保留（docs/investigation.md）。本モジュールは現在の環境に
何も適用せず、将来の許可確定時の隔離検証用。バックアップは backups/ に
保存し、リポジトリに含めない。
"""
from __future__ import annotations

import hashlib
import shutil
import tempfile
from pathlib import Path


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
    if version not in known_versions:
        raise UnknownVersionError(f"未知バージョン {version}: 処理を停止")


def backup_file(source: Path, backups_dir: Path, version: str, known_versions: list[str]) -> Path:
    """既知版のみバックアップ。バックアップ名に元のSHA256を記録する。"""
    require_known_version(version, known_versions)
    digest = sha256_file(source)
    backups_dir.mkdir(parents=True, exist_ok=True)
    backup = backups_dir / f"{source.name}.bak.{digest}"
    shutil.copy2(source, backup)
    return backup


def restore_file(backup: Path, target: Path) -> Path:
    """バックアップ名に記録されたハッシュと内容を照合してから復元する。

    照合失敗は HashMismatchError（復元しない）。復元後のファイルも
    同じハッシュであることを検証する。
    """
    name_digest = backup.name.rsplit(".", 1)[-1]
    actual = sha256_file(backup)
    if actual != name_digest:
        raise HashMismatchError("バックアップのハッシュ照合失敗")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        shutil.copy2(backup, staged)
        if sha256_file(staged) != actual:
            raise HashMismatchError("復元前のハッシュ不一致")
        staged.replace(target)
    finally:
        staged.unlink(missing_ok=True)
    if sha256_file(target) != actual:
        raise HashMismatchError("復元後のハッシュ不一致")
    return target
