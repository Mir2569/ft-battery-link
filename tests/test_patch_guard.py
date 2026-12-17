import pytest

from ft_battery_bridge.patch_guard import (
    HashMismatchError,
    UnknownVersionError,
    backup_file,
    require_known_version,
    restore_file,
    sha256_file,
)


def test_unknown_version_stops(tmp_path):
    target = tmp_path / "file.dll"
    target.write_bytes(b"data")
    with pytest.raises(UnknownVersionError):
        require_known_version("9.9.9-unknown", ["1.0.0"])
    with pytest.raises(UnknownVersionError):
        backup_file(target, tmp_path / "backups", "9.9.9-unknown", ["1.0.0"])


def test_backup_and_hash_verified_restore(tmp_path):
    target = tmp_path / "file.dll"
    original = b"original-content"
    target.write_bytes(original)
    backup = backup_file(target, tmp_path / "backups", "1.0.0", ["1.0.0"])
    assert sha256_file(backup) == sha256_file(target)

    # 改変後に復元
    target.write_bytes(b"modified")
    restore_file(backup, target)
    assert target.read_bytes() == original


def test_restore_refuses_hash_mismatch(tmp_path):
    target = tmp_path / "file.dll"
    target.write_bytes(b"original")
    backup = backup_file(target, tmp_path / "backups", "1.0.0", ["1.0.0"])
    # バックアップ内容が改ざんされていたら復元しない
    backup.write_bytes(b"tampered")
    with pytest.raises(HashMismatchError):
        restore_file(backup, target)
    assert target.read_bytes() == b"original"
