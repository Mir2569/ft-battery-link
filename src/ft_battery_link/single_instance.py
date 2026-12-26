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


class SingleInstanceGuard:
    """多重起動防止 Mutex とウィンドウ復元イベントをスコープ管理するガード。"""

    def __init__(self, name: str = MUTEX_NAME, event_name: str = ACTIVATE_EVENT_NAME) -> None:
        self._name = name
        self._event_name = event_name
        self._handles: list[int] = []
        self._event: int | None = None
        self._lock_path: str | None = None

    @property
    def _state_handles(self) -> list[int]:
        return self._handles

    @property
    def _state_event(self) -> int | None:
        return self._event

    @_state_event.setter
    def _state_event(self, value: int | None) -> None:
        self._event = value

    @property
    def _state_lock_file(self) -> str | None:
        return self._lock_path

    @_state_lock_file.setter
    def _state_lock_file(self, value: str | None) -> None:
        self._lock_path = value

    def acquire(self, name: str | None = None) -> bool:
        """起動権を得れば True。既に起動なら False。"""
        target = self._name if name is None else name
        if os.name == "nt":
            import ctypes

            k32 = _kernel32()
            _bind_types(k32)
            # 旧版が後から起動した場合にも二重起動を防ぐ。
            handles = []
            for key in ((target, LEGACY_MUTEX) if target == MUTEX_NAME else (target,)):
                handle = k32.CreateMutexW(None, False, key)
                if handle:
                    handles.append(handle)
                if not handle or ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
                    for acquired in handles:
                        k32.CloseHandle(acquired)
                    return False
            self._state_handles.extend(handles)
            return True
        # 非Windows: PIDを記した排他ロックファイル
        path = os.path.join(tempfile.gettempdir(), target)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        os.write(fd, str(os.getpid()).encode("ascii"))
        os.close(fd)
        self._state_lock_file = path
        return True

    def listen_activate_signal(self, event_name: str | None = None) -> bool:
        """既存ウィンドウ復元用の名前付きイベントを作成する（Windows のみ）。"""
        target = self._event_name if event_name is None else event_name
        if os.name != "nt":
            return False
        if self._state_event:
            return True
        k32 = _kernel32()
        _bind_types(k32)
        event = k32.CreateEventW(None, False, False, target)
        if event:
            self._state_event = event
            return True
        return False

    def close_activate_signal(self) -> None:
        """ウィンドウ復元イベントハンドルを閉じる。"""
        if os.name == "nt" and self._state_event:
            k32 = _kernel32()
            _bind_types(k32)
            k32.CloseHandle(self._state_event)
            self._state_event = None

    def poll_activate_signal(self) -> bool:
        """ウィンドウ復元シグナルが届いていれば True（自動リセット・非ブロッキング）。"""
        if os.name != "nt" or not self._state_event:
            return False
        k32 = _kernel32()
        _bind_types(k32)
        return k32.WaitForSingleObject(self._state_event, 0) == WAIT_OBJECT_0

    def release(self) -> None:
        if os.name == "nt":
            k32 = _kernel32()
            _bind_types(k32)
            while self._state_handles:
                k32.CloseHandle(self._state_handles.pop())
            self.close_activate_signal()
        lock_file = self._state_lock_file
        if lock_file is not None:
            try:
                os.unlink(lock_file)
            except OSError:
                pass
            self._state_lock_file = None

    def __enter__(self) -> "SingleInstanceGuard":
        if not self.acquire():
            raise RuntimeError("already running")
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()


class _ModuleSingleInstanceGuard(SingleInstanceGuard):
    """既存モジュール変数（テストによる monkeypatch 含む）と同期する既定ガード。"""

    @property
    def _state_handles(self) -> list[int]:
        return _mutex_handles

    @property
    def _state_event(self) -> int | None:
        return _activate_event

    @_state_event.setter
    def _state_event(self, value: int | None) -> None:
        global _activate_event
        _activate_event = value

    @property
    def _state_lock_file(self) -> str | None:
        return _lock_file

    @_state_lock_file.setter
    def _state_lock_file(self, value: str | None) -> None:
        global _lock_file
        _lock_file = value


_default_guard = _ModuleSingleInstanceGuard()


def acquire(name: str = MUTEX_NAME) -> bool:
    """起動権を得れば True。既に起動なら False。"""
    return _default_guard.acquire(name)


def listen_activate_signal(event_name: str = ACTIVATE_EVENT_NAME) -> bool:
    """既存ウィンドウ復元用の名前付きイベントを作成する（Windows のみ）。"""
    return _default_guard.listen_activate_signal(event_name)


def close_activate_signal() -> None:
    """ウィンドウ復元イベントハンドルを閉じる。"""
    _default_guard.close_activate_signal()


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
    return _default_guard.poll_activate_signal()


def release() -> None:
    _default_guard.release()
