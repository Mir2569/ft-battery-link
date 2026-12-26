import os

import pytest

from ft_battery_link.single_instance import (
    SingleInstanceGuard,
    acquire,
    close_activate_signal,
    listen_activate_signal,
    poll_activate_signal,
    release,
    signal_existing,
)


@pytest.mark.skipif(os.name != "nt", reason="named mutex はWindowsのみ実検証")
def test_mutex_single_instance_windows():
    name = f"FTBatteryLink.TestMutex.{os.getpid()}"
    try:
        assert acquire(name) is True
        assert acquire(name) is False
    finally:
        release()
    try:
        assert acquire(name) is True
    finally:
        release()


@pytest.mark.skipif(os.name != "nt", reason="named event はWindowsのみ実検証")
def test_activate_signal_windows():
    event_name = f"FTBatteryLink.TestShowWindow.{os.getpid()}"
    try:
        assert listen_activate_signal(event_name) is True
        assert poll_activate_signal() is False
        assert signal_existing(event_name) is True
        assert poll_activate_signal() is True
        # 自動リセット後は False に戻る
        assert poll_activate_signal() is False
    finally:
        close_activate_signal()


@pytest.mark.skipif(os.name != "nt", reason="named mutex はWindowsのみ実検証")
def test_single_instance_guard_context_manager():
    name = f"FTBatteryLink.TestGuard.{os.getpid()}"
    event_name = f"FTBatteryLink.TestGuardEvent.{os.getpid()}"
    with SingleInstanceGuard(name, event_name) as guard:
        assert guard.listen_activate_signal() is True
        assert guard.poll_activate_signal() is False
        assert signal_existing(event_name) is True
        assert guard.poll_activate_signal() is True
        with pytest.raises(RuntimeError):
            with SingleInstanceGuard(name, event_name):
                pass
    # コンテキスト終了後は再取得できる
    with SingleInstanceGuard(name, event_name):
        pass
