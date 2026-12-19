# 構成・ビルド

[README](../README.md) | [English](structure.en.md)

## プロジェクト構成

- `src/ft_battery_link/__main__.py`: アプリ起動入口（多重起動防止・エンジン/通知/GUI/OpenVR状態ブリッジ/ローカルHTTP 接続）
- `src/ft_battery_link/config.py`: 設定の保存・読み出し（`%APPDATA%\FTBatteryLink`。秘密を含めない）
- `discovery.py`: Baballonia の `LocalSettings.json`（`LastOpenedFaceCamera`）からホストのみ抽出
- `mdns.py`: MDNS設定名の名前解決（短名に `.local` を一度だけ補う。二重付加しない）
- `state.py`: 検証済み最終IPのローカルのみ記憶（`state.json`。外部送信しない）
- `fetch.py`: LAN内機器の `GET /` 先頭256バイトのみ。リダイレクト・ループバック・別機器を拒否
- `soc.py`: `window.__SOC` / `__VER` / `__MDNS` の独立抽出と検証（単一の真実装）
- `version.py`: 版番号の解析・比較用ユーティリティ。GUIでの最新版判定には使用しません
- `engine.py`: サンプリング（30秒取得・75秒失効）と接続先選択（手動優先・検証済みIPフォールバック）
- `notify.py`: 閾値状態機械、FW更新後の設定名変更/空名の1回通知
- `xsoverlay.py`: XSOverlay 公式 WebSocket（通知送信のみ。手首電池一覧への残量提供は同梱 OpenVR ドライバーが担当）
- `openvr_bridge.py`: 同梱 SteamVR（OpenVR）仮想バッテリードライバー向けのアトミック JSON 状態出力（`%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json`、機器への追加通信なし）および `vrpathreg.exe` 登録補助
- `local_http.py`: 外部連携用のローカル限定 HTTP サーバー（任意・既定OFF、`127.0.0.1:42137/ft` で残量整数または `null`、`127.0.0.1:42137/icon.png` でアプリアイコン PNG のみ）
- `gui.py`: 日英GUI（システム連動/ダーク/ライトテーマ・カスタム残量ゲージ・タブ切替）・トレイ常駐（任意）・本体設定画面、公式Discord、更新ガイドを開くボタン
- `icons.py`: オリジナルアイコン生成（汎用「顔＋バッテリー」のウィンドウ/EXE用ICO・PNG、残量連動トレイアイコン）
- `assets/`: 自作アプリアイコン（`app_icon.ico` / `app_icon.png`）
- `i18n.py`: 日英文字列表（公開文書にローカル情報を含めない）
- `single_instance.py`: 多重起動防止と再起動時の既存ウィンドウ復元（Windows named mutex / named event）
- `auto_start.py`: 起動時に HKCU Run の登録先・最小化オプション（`--minimized`）を確認し、設定保存時に自動起動を登録・解除
- `patch_guard.py`: バックアップ・ハッシュ照合復元・未知版停止の基盤（パッチ適用自体は保留。現環境に適用しない）
- `run.py` / `ft-battery-link.spec` / `scripts/generate_icons.py`: PyInstaller EXE 入口・ビルド定義（バイトコード出力抑止と外部 `lib/pystray` 読み込み）・アイコン生成スクリプト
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
python scripts/build.py --openvr-include <OPENVR_HEADERS_DIR>   # dist/ にセットアップ・ポータブルZIP・SHA256SUMS.txt
```

## 未測定項目

実機NareFaceへの接続、HMD共存、長時間負荷と映像への影響、PythonなしPCでの実動作（EXEの実行確認）、アンインストールは未測定です。
