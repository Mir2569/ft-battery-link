# OpenVR 仮想バッテリードライバー（Issue #70）

同梱 SteamVR（OpenVR）仮想バッテリードライバー（`ftbatterylink`）の C++17 ソース、パッケージ定義、独自アイコン・不可視レンダーモデル生成スクリプト、および単体検証用 PoC ブリッジを格納しています。

- 本番アプリ側の状態出力・`vrpathreg.exe` 補助は [`src/ft_battery_link/openvr_bridge.py`](../../src/ft_battery_link/openvr_bridge.py) に統合されています。
- 配布用ビルド（[`scripts/build.py`](../../scripts/build.py)）では、`--openvr-include`（または環境変数 `OPENVR_INCLUDE_DIR`）を指定すると本ディレクトリのソースと定義から `driver/ftbatterylink` パッケージと `licenses/openvr/LICENSE` を生成して同梱します。

## 構成

- `src/driver_ftbatterylink.cpp`: OpenVR 仮想バッテリードライバー本体（Windows x64 / C++17）
- `src/state_json_parser.h` / `src/state_json_c_api.cpp`: 外部依存なしの厳格 JSON パーサー・TTL 評価器および単体テスト用 C ABI ラッパー
- `CMakeLists.txt`: OpenVR SDK ヘッダ（`openvr_driver.h`）を指定して `driver_ftbatterylink.dll` を単体ビルドする設定
- `driver_package/`: SteamVR ドライバーパッケージ定義（`driver.vrdrivermanifest`, `resources/driver.vrresources`, `resources/settings/default.vrsettings`, `resources/input/ftbatterylink_profile.json`, `resources/localization/localization.json`）
- `generate_poc_icons.py`: SteamVR 規約（32x32 / 64x64 `@2x`）の自作「FT」シルエット PNG アイコン 6 種と、デフォルト 3D メッシュへのフォールバックを防ぐ面積ゼロの不可視レンダーモデル（`ftbatterylink_ft.{obj,mtl,tga}`）を生成するスクリプト
- `bridge_poc.py`: 既存の `BatteryMonitor` / `BatterySnapshot` を再利用し、機器への追加通信なしで状態 JSON を出力する単体検証・デモ用スクリプト

## 1. 合成データによる単体・デモ検証（SteamVR 不要）

```powershell
$env:PYTHONPATH = "src"
.venv\Scripts\python.exe poc\openvr_driver\bridge_poc.py --demo
.venv\Scripts\python.exe -m pytest tests\test_openvr_poc.py -q
```

## 2. 配布パッケージへのビルド（Windows x64 / MSVC）

OpenVR SDK（[ValveSoftware/openvr](https://github.com/ValveSoftware/openvr) `v2.18.4`、BSD 3-Clause License）の `headers/openvr_driver.h` を外部ディレクトリに配置し、`scripts/build.py` に `--openvr-include` を渡します（本リポジトリには第三者ヘッダをコミットしていません）。

```powershell
.venv\Scripts\python.exe scripts\build.py --portable-only --openvr-include "<OPENVR_HEADERS_DIR>"
```

技術調査・設計根拠の詳細は [docs/issue70_openvr_wrist_investigation.md](../../docs/issue70_openvr_wrist_investigation.md) を参照してください。
