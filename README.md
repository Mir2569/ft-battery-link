# FT Battery Bridge（仮称）

[English](README.en.md) | 日本語

NareFace（ナレトラ）の電池残量とファームウェア版を、XSOverlay の公式 WebSocket API と連携して表示する非公式個人アプリです。Windows 10/11 x64。正式名称は保留しています。

> 非公式アプリです。NareMotion / XSOverlay / Valve の承認・支援ではありません。

## 機能

- 接続先自動検出: Baballonia の設定ファイル `LocalSettings.json`（アプリの標準保存場所 `%APPDATA%\ProjectBabble\ApplicationData`）の `LastOpenedFaceCamera` からカメラURLのホストのみ抽出。設定全文・映像・認証情報は読みない。LAN外解決されるホスト・認証情報入りURL・デバイスパスは拒否
- 手動指定: LAN内のIPまたはホスト名（自動検出より先に尊重。ループバックは接続先として拒否）
- MDNS設定名表示: 機器ページの `window.__MDNS` を表示（マーカー未検出と空名を区別）。実測の短名（例 `nareface`）は mDNS 標準形として `.local` を一度だけ補って解決し、既に `.local` の名前は二重付加しない。解決結果とIP一致状態を別表示（失敗・不一致は「消失」と断定しない）
- 検証済みIP: 残量取得に成功した接続先IPをローカルのみ記憶（`%APPDATA%\FTBatteryBridge\state.json`）。自動検出・名前解決失敗時は記憶したIPへ自動フォールバック。設定画面ボタンで機器のルートページ（`/` のみ・`/ota` は使用しない）を開ける
- FW更新後の設定名案内: 版変更時に設定名が空または変更されていた場合のみ、復旧案内を1回通知
- 残量表示: 機器の `/` ルートページ先頭256バイトから `window.__SOC`（0〜100整数検証）と `window.__VER` を独立抽出。版が欠落しても残量を表示
- XSOverlay 稼働時: 30秒取得・15秒表示更新・75秒失効
- 閾値通知: 20/10/5% で各段階一度だけ無音通知、25%以上で再有効化。XSOverlay 停止中は休止、復帰時に再開
- FW 確認: 現在版・確認済み最新版・確認日時・手動確認・任意の24時間ごと確認（既定OFF）。出典確認済み情報のみ最新版として扱い、公式根拠がない場合は「確認できません」を表示
- 日英GUI: 残量バー、接続・XSOverlay・手首表示状態、最終更新、FW欄、閾値変更、接続/通知テスト、設定保存、診断
- トレイ常駐・多重起動防止・任意の自動起動（既定OFF）

## 表示に関する重要な保留事項

- **手首の既存電池一覧への FT 追加は保留**です。XSOverlay 公式 WebSocket API にはカスタム電池を電池一覧に追加するコマンドが存在しません（開発者資料を確認。読み取り専用の `RequestDeviceInformation` のみ）。ローカルパッチは Steam Subscriber Agreement により Valve の書面同意なしには改変・配布ができないため適用しません。独立パネルや通知だけでは仕様上の達成とは扱いません。日英の問い合わせ文を作成しています（未送信）。

## 導入手順

1. ZIP（`ft-battery-bridge.zip`）と `SHA256SUMS.txt` を取得し、SHA256照合する
2. ZIPを解凍して `ft-battery-bridge.exe` を実行する（Python不要）
3. 初回起動時に設定ファイル `%APPDATA%\FTBatteryBridge\settings.json` が作成される
4. 接続先を自動検出できない場合は `device_host` にLAN内IP/ホスト名を設定する

## 更新・復旧・削除

- 更新: 新しいZIPをSHA256照合して展開し、旧EXEを置き換える
- 復旧: 設定が破損した場合は `settings.json` を削除すると既定値で再起動する
- 削除: EXEを削除し、`%APPDATA%\FTBatteryBridge` を削除する。自動起動をONにしていた場合は、アプリ内のチェックをOFFにしてから削除する（HKCU の Run キー `FTBatteryBridge` 値が削除される）

## 開発・ビルド

```
python -m venv .venv
pip install -r requirements-dev.txt
python -m pytest tests -q
python scripts/build.py   # dist/ に EXE・ZIP・SHA256SUMS.txt
```

## プライバシー

利用統計なし。取得するのはLAN内機器の `/` 先頭バイトとローカルXSOverlay WebSocketのみ。映像・設定全文・認証情報を取得/保存しない。詳細: docs/privacy.md

## 調査報告・ライセンス

- 規約・API調査: docs/investigation.md（確認日・根拠URL・引用・判断理由・未確認点）
- 第三者ライセンス: docs/third_party_licenses.md
- 本アプリコード: MIT（LICENSE）

## 未測定項目

実機NareFaceへの接続、HMD共存、長時間負荷と映像への影響、PythonなしPCでの実動作（EXEの実行確認）、アンインストールは未測定です。手順は README のとおり。検証は合成データによる隔離テストのみ実施済み。
