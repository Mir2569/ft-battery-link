import os

import pytest

from ft_battery_link.single_instance import (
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
