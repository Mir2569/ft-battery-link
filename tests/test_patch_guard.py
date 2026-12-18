import pytest

from ft_battery_link.patch_guard import (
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


def test_patch_guard_hardening(tmp_path):
    import os
    import stat

    with pytest.raises(TypeError):
        require_known_version("1.0", "1.0.4c")  # type: ignore[arg-type]

    target = tmp_path / "file.dll"
    target.write_bytes(b"original")
    bdir = tmp_path / "backups"
    b1 = backup_file(target, bdir, "1.0.0", ["1.0.0"])
    mtime1 = b1.stat().st_mtime_ns
    # 同一内容の有効バックアップが存在する場合は上書きしない
    b2 = backup_file(target, bdir, "1.0.0", ["1.0.0"])
    assert b1 == b2 and b2.stat().st_mtime_ns == mtime1

    # 別ファイル名や期待ハッシュ不一致は拒否
    other = tmp_path / "other.dll"
    other.write_bytes(b"original")
    other_bak = backup_file(other, bdir, "1.0.0", ["1.0.0"])
    with pytest.raises(HashMismatchError):
        restore_file(other_bak, target)
    with pytest.raises(HashMismatchError):
        restore_file(b1, target, expected_digest="0" * 64)

    # 読取専用属性付きファイルへの復元が成功する
    os.chmod(target, stat.S_IREAD)
    try:
        restore_file(b1, target, expected_digest=sha256_file(b1))
    finally:
        if target.exists():
            os.chmod(target, stat.S_IWRITE | stat.S_IREAD)
    assert target.read_bytes() == b"original"
