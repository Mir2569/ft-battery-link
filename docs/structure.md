# 構成・ビルド

[README](../README.md) | [English](structure.en.md)

## プロジェクト構成

NARE FACIAL TRACKER（ナレトラ）から取得した残量を PC 表示・手首表示・通知に使います。手首表示と低残量通知は、XSOverlay に届くまでの経路が異なります。

```mermaid
flowchart TD
    A["手動設定"] --> D["接続先を選択"]
    B["Baballonia 設定"] --> D
    C["検証済みIP"] --> D
    D --> E["ナレトラ<br/>から取得"] --> F["残量・FW版・<br/>設定名を検証"]
    F --> G["画面とトレイ"]
    F --> H["ローカル<br/>状態ファイル"] --> I["同梱 OpenVR<br/>ドライバー"] --> J["SteamVR"] --> K["XSOverlay<br/>手首の電池一覧"]
    F --> L["残量の閾値判定"] --> M["公式 WebSocket"] --> N["XSOverlay<br/>低残量通知"]
```

| 構成要素 | 役割 | 主な実装ファイル |
|---|---|---|
| 接続先 | 手動指定を優先。空欄なら Baballonia の `LastOpenedFaceCamera` を調べ、検出できないときは最後に検証したIPを使います。 | [config.py](../src/ft_battery_link/config.py), [discovery.py](../src/ft_battery_link/discovery.py), [state.py](../src/ft_battery_link/state.py), [engine.py](../src/ft_battery_link/engine.py) |
| 機器からの取得 | LAN 内の機器から `GET /` の本文先頭256バイトだけを読み、リダイレクトを追跡しません。残量・FW版・設定名を個別に検証します。 | [fetch.py](../src/ft_battery_link/fetch.py), [soc.py](../src/ft_battery_link/soc.py) |
| 取得と失効 | 既定で30秒ごとに取得し、最後の成功から75秒を超えた値は失効します。接続先の変更時には旧残量を無効化します。 | [engine.py](../src/ft_battery_link/engine.py), [gui.py](../src/ft_battery_link/gui.py) |
| 画面とトレイ | 画面に残量とFW版を、トレイに残量を表示します。FW版が不明でも残量は表示します。 | [gui.py](../src/ft_battery_link/gui.py), [icons.py](../src/ft_battery_link/icons.py) |
| 手首の電池一覧 | `openvr_battery_state.json` を追加の機器通信なしで更新します。同梱ドライバーが残量を SteamVR に渡し、XSOverlay が手首に表示します。 | [openvr_bridge.py](../src/ft_battery_link/openvr_bridge.py), [driver_ftbatterylink.cpp](../poc/openvr_driver/src/driver_ftbatterylink.cpp) |
| 低残量通知 | 既定で20%、10%、5%の各段階で1回ずつ `SendNotification` を送り、25%以上で再び通知できるようにします。 | [notify.py](../src/ft_battery_link/notify.py), [gui.py](../src/ft_battery_link/gui.py), [xsoverlay.py](../src/ft_battery_link/xsoverlay.py) |

### 起動・設定と補助機能

- `__init__.py`: パッケージ版番号（`__version__`。`fetch.py` の `User-Agent` と `scripts/build.py` のインストーラー版番号が参照）
- `__main__.py`: アプリ起動入口（多重起動防止・エンジン/通知/GUI/OpenVR状態ブリッジの接続）
- `config.py`: 設定の保存・読み出し（`%APPDATA%\FTBatteryLink`。秘密を含めない）
- `mdns.py`: MDNS設定名の名前解決（短名に `.local` を一度だけ補う。二重付加しない）
- `state.py`: 検証済み最終IPのローカルのみ記憶（`state.json`。外部送信しない）
- `version.py`: 版番号の解析・比較用ユーティリティ。GUIでの最新版判定には使用しません
- `notify.py`: FW更新後の設定名変更/空名の1回通知
- `openvr_bridge.py`: 同梱 SteamVR（OpenVR）仮想バッテリードライバー向けのアトミック JSON 状態出力（`%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json`、機器への追加通信なし）および `openvrpaths.vrpath` の読み取り専用登録状態確認
- `gui.py`: 日英GUI（システム連動/ダーク/ライトテーマ・カスタム残量ゲージ・タブ切替）・トレイ常駐（任意）・本体設定画面、公式Discord、更新ガイドを開くボタン
- `icons.py`: オリジナルアイコン生成（汎用「顔＋バッテリー」のウィンドウ/EXE用ICO・PNG、残量連動トレイアイコン）
- `assets/`: 自作アプリアイコン（`app_icon.ico` / `app_icon.png`）
- `i18n.py`: 日英文字列表（公開文書にローカル情報を含めない）
- `single_instance.py`: 多重起動防止と再起動時の既存ウィンドウ復元（Windows named mutex / named event）
- `auto_start.py`: 起動時に HKCU Run の登録先・最小化オプション（`--minimized`）を確認し、設定保存時に自動起動を登録・解除
- `run.py` / `ft-battery-link.spec` / `scripts/generate_icons.py` / `scripts/notice.ja.txt` / `scripts/notice.en.txt`: PyInstaller EXE 入口・ビルド定義（バイトコード出力抑止と外部 `lib/pystray` 読み込み）・アイコン生成スクリプト・インストーラー用日英お知らせ文面
- `poc/openvr_driver/`: 同梱 SteamVR 仮想バッテリードライバー（`src/driver_ftbatterylink.cpp`, `driver_package/`, 自作「FT」アイコンおよび不可視レンダーモデル生成 `generate_poc_icons.py`）。`scripts/build.py` が `driver/ftbatterylink` としてビルド・パッケージ化

## 開発・ビルド

Windows x64 と Python 3.12 を使用します。[ビルドスクリプト](../scripts/build.py) でポータブル ZIP（`--openvr-include` または `OPENVR_INCLUDE_DIR` 指定時は MSVC x64 で `driver_ftbatterylink.dll` もビルドして同梱）を生成し、同じ内容を [Inno Setup](../scripts/setup.iss) に渡します。

OpenVRヘッダーの指定を省略するとドライバーは同梱されません。手首表示を使う場合は、配布物に `driver/ftbatterylink/bin/win64/driver_ftbatterylink.dll` が含まれていることを確認してください。

```
python -m venv .venv
.venv\Scripts\activate      # PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest tests -q
# Inno Setup 6.4以降の6系の ISCC.exe をPATHに追加。ZIPのみなら --portable-only を指定
# OpenVR SDK (v2.18.4) の openvr_driver.h 配置先を --openvr-include で指定すると SteamVR ドライバーも同梱
python scripts/build.py --openvr-include <OPENVR_HEADERS_DIR>   # dist/ にセットアップ・ポータブルZIP
```
