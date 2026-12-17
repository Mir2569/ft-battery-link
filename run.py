"""EXE化用の入口スクリプト（src/ をパスに含めてパッケージを起動する）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from ft_battery_bridge.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
