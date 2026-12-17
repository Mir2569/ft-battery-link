# プライバシー方針

## 収集しない情報

- 利用統計・ telemetry・外部送信一切なし
- 機器の映像、設定全文、認証情報（トークン・パスワード）を取得・保存しない
- 個人の実IP・パスをコードやリポジトリに固定しない

## ローカルに保存する情報

- `%APPDATA%\FTBatteryBridge\settings.json`: 言語、閾値、接続先（ユーザーが手動指定した場合のLAN内IP/ホスト名）、周期設定のみ。秘密情報は含まない
- `%APPDATA%\FTBatteryBridge\state.json`: 残量取得に成功したLAN内IP（検証済み最終IP）と確認日時。このPCのローカルのみで、外部送信・同期しない
- Baballonia の `LocalSettings.json` を最大1 MiBまでローカルで解析し、使用するのは `LastOpenedFaceCamera` キーの値だけ。設定全文・認証情報を保存しない
- バックアップ（将来の許可パッチ用基盤のみ）: `backups/` ローカル。リポジトリに含めない

## ネットワークアクセス

- LAN内機器（私用ネットワーク範囲のみ解決されるホスト。ループバックは拒否）の `GET /` 先頭256バイトのみ。リダイレクトは追跡しない
- Baballonia の設定ファイル `LocalSettings.json`（ローカルファイル読み取りのみ・ネットワーク送信なし）から `LastOpenedFaceCamera` キーの値だけを読む
- XSOverlay のローカル WebSocket `ws://localhost:42070`（通知送信のみ）
- FW確認は出典確認済みローカルJSONのみ。外部URLへの自動アクセスは行わない
