"""多重起動防止。

Windows は named mutex（CreateMutexW + ERROR_ALREADY_EXISTS）。
それ以外はロックファイル（O_CREAT|O_EXCL）で代用。

Windows x64 では HANDLE が 64bit なので、ctypes の既定（32bit int）ままだと
上位ビットが切り詰められる。argtypes/restype を明示し、
WinDLL(use_last_error=True) + ctypes.get_last_error() で LastError を安全に取得する。
"""
from __future__ import annotations

import os
import tempfile

MUTEX_NAME = "FTBatteryLink.SingleInstance"
ACTIVATE_EVENT_NAME = "FTBatteryLink.ShowWindow"

ERROR_ALREADY_EXISTS = 183
EVENT_MODIFY_STATE = 0x0002
WAIT_OBJECT_0 = 0x00000000

LEGACY_MUTEX = "FTBatteryBridge.SingleInstance"
_mutex_handles: list[int] = []
_activate_event: int | None = None
_lock_file: str | None = None


def _kernel32():
    import ctypes

    # use_last_error=True: Python/ctypes 内部処理でスレッドの LastError が
    # 上書きされるのを避ける（独立 GetLastError() 呼び出しを使わない）
    return ctypes.WinDLL("kernel32", use_last_error=True)


def _bind_types(k32) -> None:
    import ctypes
    from ctypes import wintypes

    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    k32.CreateEventW.restype = wintypes.HANDLE
    k32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    k32.OpenEventW.restype = wintypes.HANDLE
    k32.SetEvent.argtypes = [wintypes.HANDLE]
    k32.SetEvent.restype = wintypes.BOOL
    k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k32.WaitForSingleObject.restype = wintypes.DWORD
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL


def acquire(name: str = MUTEX_NAME) -> bool:
    """起動権を得れば True。既に起動なら False。"""
    global _lock_file
    if os.name == "nt":
        import ctypes

        k32 = _kernel32()
        _bind_types(k32)
        # 旧版が後から起動した場合にも二重起動を防ぐ。
        handles = []
        for key in ((name, LEGACY_MUTEX) if name == MUTEX_NAME else (name,)):
            handle = k32.CreateMutexW(None, False, key)
            if handle:
                handles.append(handle)
            if not handle or ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
                for acquired in handles:
                    k32.CloseHandle(acquired)
                return False
        _mutex_handles.extend(handles)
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


def listen_activate_signal(event_name: str = ACTIVATE_EVENT_NAME) -> bool:
    """既存ウィンドウ復元用の名前付きイベントを作成する（Windows のみ）。"""
    global _activate_event
    if os.name != "nt":
        return False
    if _activate_event:
        return True
    k32 = _kernel32()
    _bind_types(k32)
    event = k32.CreateEventW(None, False, False, event_name)
    if event:
        _activate_event = event
        return True
    return False


def close_activate_signal() -> None:
    """ウィンドウ復元イベントハンドルを閉じる。"""
    global _activate_event
    if os.name == "nt" and _activate_event:
        k32 = _kernel32()
        _bind_types(k32)
        k32.CloseHandle(_activate_event)
        _activate_event = None


def signal_existing(event_name: str = ACTIVATE_EVENT_NAME) -> bool:
    """既に起動中のインスタンスへウィンドウ復元シグナルを送る（Windows のみ）。"""
    if os.name != "nt":
        return False
    k32 = _kernel32()
    _bind_types(k32)
    handle = k32.OpenEventW(EVENT_MODIFY_STATE, False, event_name)
    if not handle:
        return False
    try:
        return bool(k32.SetEvent(handle))
    finally:
        k32.CloseHandle(handle)


def poll_activate_signal() -> bool:
    """ウィンドウ復元シグナルが届いていれば True（自動リセット・非ブロッキング）。"""
    if os.name != "nt" or not _activate_event:
        return False
    k32 = _kernel32()
    _bind_types(k32)
    return k32.WaitForSingleObject(_activate_event, 0) == WAIT_OBJECT_0


def release() -> None:
    global _lock_file
    if os.name == "nt":
        k32 = _kernel32()
        _bind_types(k32)
        while _mutex_handles:
            k32.CloseHandle(_mutex_handles.pop())
        close_activate_signal()
    if _lock_file is not None:
        try:
            os.unlink(_lock_file)
        except OSError:
            pass
        _lock_file = None
