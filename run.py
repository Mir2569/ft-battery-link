"""EXE化用の入口スクリプト（src/ をパスに含めてパッケージを起動する）。"""
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    # ユーザー書き込み可能な lib/pystray へ __pycache__ を残さない（アンインストール残留防止）
    sys.dont_write_bytecode = True
    # トレイライブラリは利用者が交換できるように EXE の外に置く
    sys.path.append(str(Path(sys.executable).parent / "lib"))
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from ft_battery_link.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
