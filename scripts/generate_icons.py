"""アプリアイコンアセット（ICO / PNG）を再生成するユーティリティスクリプト。"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ft_battery_bridge.icons import save_icon_assets


def main() -> int:
    ico_path, png_path = save_icon_assets()
    with Image.open(ico_path) as ico_img:
        sizes = sorted(ico_img.info.get("sizes", ()))
    print(f"generated ico: {ico_path} sizes={sizes}")
    print(f"generated png: {png_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
