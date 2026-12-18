# 構成・ビルド

[README](../README.md) | [English](structure.en.md)

## プロジェクト構成

- `src/ft_battery_link/__main__.py`: アプリ起動入口（多重起動防止・エンジン/通知/GUI/ローカルHTTP 接続）
- `src/ft_battery_link/config.py`: 設定の保存・読み出し（`%APPDATA%\FTBatteryLink`。秘密を含めない）
- `discovery.py`: Baballonia の `LocalSettings.json`（`LastOpenedFaceCamera`）からホストのみ抽出
- `mdns.py`: MDNS設定名の名前解決（短名に `.local` を一度だけ補う。二重付加しない）
- `state.py`: 検証済み最終IPのローカルのみ記憶（`state.json`。外部送信しない）
- `fetch.py`: LAN内機器の `GET /` 先頭256バイトのみ。リダイレクト・ループバック・別機器を拒否
- `soc.py`: `window.__SOC` / `__VER` / `__MDNS` の独立抽出と検証（単一の真実装）
- `version.py`: 版番号の解析と比較（単一の真実装）
- `engine.py`: サンプリング（30秒取得・75秒失効）と接続先選択（手動優先・検証済みIPフォールバック）
- `notify.py`: 閾値状態機械、FW更新後の設定名変更/空名の1回通知
- `fw.py`: 出典確認済みレジストリによるFW確認（空レジストリは「確認できません」表示）
- `data/fw_registry.json`: 同梱FW確認レジストリ（出典確認済みのみ収録、未確認時は空）
- `xsoverlay.py`: XSOverlay 公式 WebSocket（通知のみ。手首一覧追加は保留）
- `local_http.py`: 互換用のローカル限定 HTTP サーバー（任意・既定OFF、`127.0.0.1:42137/ft` で残量整数または `null`、`127.0.0.1:42137/icon.png` でアプリアイコン PNG のみ）
- `gui.py`: 日英GUI（システム連動/ダーク/ライトテーマ・カスタム残量ゲージ・タブ切替）・トレイ常駐（optional）・設定画面ボタン
- `icons.py`: オリジナルアイコン生成（汎用「顔＋バッテリー」のウィンドウ/EXE用ICO・PNG、残量連動トレイアイコン）
- `assets/`: 自作アプリアイコン（`app_icon.ico` / `app_icon.png`）
- `i18n.py`: 日英文字列表（公開文書にローカル情報を含めない）
- `single_instance.py`: 多重起動防止と再起動時の既存ウィンドウ復元（Windows named mutex / named event）
- `auto_start.py`: 起動時に HKCU Run の登録先・最小化オプション（`--minimized`）を確認し、設定保存時に自動起動を登録・解除
- `patch_guard.py`: バックアップ・ハッシュ照合復元・未知版停止の基盤（パッチ適用自体は保留。現環境に適用しない）
- `run.py` / `ft-battery-link.spec` / `scripts/generate_icons.py`: PyInstaller EXE 入口・ビルド定義（バイトコード出力抑止と外部 `lib/pystray` 読み込み）・アイコン生成スクリプト

## 開発・ビルド

Windows x64 と Python 3.12 を使用します。[ビルドスクリプト](../scripts/build.py) でポータブル ZIP を生成し、同じ内容を [Inno Setup](../scripts/setup.iss) に渡します。

```
python -m venv .venv
.venv\Scripts\activate      # PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest tests -q
# Inno Setup 6.4以降の6系の ISCC.exe をPATHに追加。ZIPのみなら --portable-only を指定
python scripts/build.py   # dist/ にセットアップ・ポータブルZIP・SHA256SUMS.txt
```

## 未測定項目

実機NareFaceへの接続、HMD共存、長時間負荷と映像への影響、PythonなしPCでの実動作（EXEの実行確認）、アンインストールは未測定です。
