"""任意の自動起動。ユーザーが明示的にONにしたときだけ HKCU の Run キーを操作する。

既存環境への変更はユーザー操作経由のみ（既定OFF）。
"""
from __future__ import annotations

import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "FTBatteryBridge"


def enable(app_path: str | None = None) -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    app_path = app_path or sys.executable
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, app_path)
        return True
    except OSError:
        return False


def disable() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False
