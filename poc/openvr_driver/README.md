# OpenVR 仮想バッテリードライバー最小 PoC（Issue #70）

> [!IMPORTANT]
> 本ディレクトリは Issue #70 の技術検証用 **最小 PoC** です。  
> 本番アプリ（`src/ft_battery_link/`）および配布ビルドには統合されていません。  
> 実機へのドライバー登録・SteamVR 設定変更は、必ずユーザーの事前確認のうえ手動で実施してください。

## 構成

- `src/driver_ftbatterylink.cpp`: 最小の OpenVR 仮想バッテリードライバー（Windows x64 / C++17）
- `CMakeLists.txt`: OpenVR SDK ヘッダ（`openvr_driver.h`）を指定して `driver_ftbatterylink.dll` をビルドする設定
- `driver_package/`: SteamVR に登録するドライバーパッケージ雛形（`driver.vrdrivermanifest`, `resources/driver.vrresources`, `resources/settings/default.vrsettings`）
- `bridge_poc.py`: 既存の `BatteryMonitor` / `BatterySnapshot` を再利用し、機器への追加通信なしで状態 JSON を出力する Python ブリッジ PoC
- `generate_poc_icons.py`: SteamVR 規約（32x32 / 64x64 `@2x`）の自作「FT」シルエット PNG アイコン生成スクリプト

## 1. 合成データによる単体・デモ検証（実機・SteamVR 不要）

```powershell
$env:PYTHONPATH = "src"
.venv\Scripts\python.exe poc\openvr_driver\bridge_poc.py --demo
.venv\Scripts\python.exe -m pytest tests\test_openvr_poc.py -q
```

## 2. OpenVR ドライバー DLL のビルド手順（Windows x64 / MSVC）

OpenVR SDK（[ValveSoftware/openvr](https://github.com/ValveSoftware/openvr)、BSD 3-Clause License）の `headers/openvr_driver.h` を外部ディレクトリに用意したうえでビルドします（本リポジトリには第三者ヘッダを同梱していません）。

```powershell
# 例: x64 Native Tools Command Prompt for VS 2022（または vcvars64.bat 適用後）
cl /nologo /LD /EHsc /std:c++17 /W4 /utf-8 ^
  /DWIN32_LEAN_AND_MEAN /DNOMINMAX /D_CRT_SECURE_NO_WARNINGS ^
  /I "<OPENVR_HEADERS_DIR>" ^
  poc\openvr_driver\src\driver_ftbatterylink.cpp ^
  /Fe:build\openvr_poc\driver_ftbatterylink.dll
```

詳細な実機検証手順および完全撤去手順は [docs/issue70_openvr_wrist_investigation.md](../../docs/issue70_openvr_wrist_investigation.md) を参照してください。
