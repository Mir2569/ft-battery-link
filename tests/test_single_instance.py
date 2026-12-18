import os

import pytest

from ft_battery_link.single_instance import acquire, release


@pytest.mark.skipif(os.name != "nt", reason="named mutex はWindowsのみ実検証")
def test_mutex_single_instance_windows():
    assert acquire("FTBatteryLink.TestMutex") is True
    assert acquire("FTBatteryLink.TestMutex") is False
    release()
    assert acquire("FTBatteryLink.TestMutex") is True
    release()
