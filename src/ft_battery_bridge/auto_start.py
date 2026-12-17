r"""任意の自動起動。ユーザーが明示的にONにしたときだけ HKCU の Run キーを操作する。

既存環境への変更はユーザー操作経由のみ（既定OFF）。
登録は EXE（PyInstaller frozen）実行時のみ行う。Python 直接実行時に
sys.executable（python.exe 単体）を登録するとアプリ本体が起動しないため
False を返す（GUI側で失敗を通知する）。
パスは空白入り環境（C:\Program Files 等）でも解釈破綻しないよう引用する。
"""
from __future__ import annotations

import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "FTBatteryBridge"


def enable(app_path: str | None = None) -> bool:
    if sys.platform != "win32":
        return False
    # frozen（EXE化）時のみ登録する。それでは本体起動コマンドを作れない
    if app_path is None and not getattr(sys, "frozen", False):
        return False
    app_path = app_path or sys.executable
    quoted = f'"{app_path}"'
    import winreg

    try:
        # Run サブキー未作成の環境でも CreateKeyEx で作成する（OpenKey の FileNotFoundError 回避）
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, quoted)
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
        # 登録が無い場合は「削除済み」とみなす
        return True
    except OSError:
        return False
