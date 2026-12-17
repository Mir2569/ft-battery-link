"""多重起動防止。

Windows は named mutex（CreateMutexW + ERROR_ALREADY_EXISTS）。
それ以外はロックファイル（O_CREAT|O_EXCL）で代用。
"""
from __future__ import annotations

import os
import tempfile

MUTEX_NAME = "FTBatteryBridge.SingleInstance"

_mutex_handle = None
_lock_file: str | None = None


def acquire(name: str = MUTEX_NAME) -> bool:
    """起動権を得れば True。既に起動なら False。"""
    global _mutex_handle, _lock_file
    if os.name == "nt":
        import ctypes

        handle = ctypes.windll.kernel32.CreateMutexW(None, False, name)
        if not handle:
            return False
        if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            # この呼び出しで作られたハンドルは必ず閉じる（mutex残存防止）
            ctypes.windll.kernel32.CloseHandle(handle)
            return False
        _mutex_handle = handle
        return True

    # 非Windows: PIDを記した排他ロックファイル
    path = os.path.join(tempfile.gettempdir(), name)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    os.write(fd, str(os.getpid()).encode("ascii"))
    os.close(fd)
    _lock_file = path
    return True


def release() -> None:
    global _mutex_handle, _lock_file
    if os.name == "nt" and _mutex_handle is not None:
        import ctypes

        ctypes.windll.kernel32.CloseHandle(_mutex_handle)
        _mutex_handle = None
    if _lock_file is not None:
        try:
            os.unlink(_lock_file)
        except OSError:
            pass
        _lock_file = None
