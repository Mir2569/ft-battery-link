# プライバシー方針

[README](../README.md) | [English](#privacy-policy) | 日本語

## 収集しない情報

- アプリは利用統計やテレメトリを収集・送信しません
- 機器の映像、設定全文、認証情報（トークン・パスワード）を取得・保存しません
- 個人の実 IP や個人パスをコードやリポジトリに固定しません

## ローカルに保存する情報

- `%APPDATA%\FTBatteryLink\settings.json`: 秘密情報や認証情報は含みませんが、以下のアプリ設定値を保存します（`baballonia_settings_path` にはローカルファイルパス、`device_host` には手動入力した LAN 内 IP / ホスト名を含み得るため、外部共有時は注意してください）:
  - `language`（表示言語）
  - `theme`（GUI テーマ: `system` / `dark` / `light`）
  - `device_host`, `device_port`（手動指定の接続先ホスト・ポート）
  - `use_baballonia_detection`, `baballonia_settings_path`（Baballonia 自動検出の有効設定・設定ファイルパス）
  - `thresholds`, `reenable_at`（通知閾値・再有効化残量）
  - `fetch_interval_seconds`, `display_interval_seconds`, `expire_seconds`（取得・表示更新・失効周期）
  - `xsoverlay_ws_url`（ループバック WebSocket URL のみ受理）
  - `wrist_battery_display`（旧互換用の未使用フラグ）
  - `openvr_driver_enabled`（SteamVR 仮想バッテリー連携の有効設定・既定 ON）
  - `auto_start`（保存時の設定。EXE起動時はセットアップと共通の HKCU Run キー `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` の `FTBatteryLink` 登録を優先）
  - `auto_start_minimized`（自動起動時の最小化・タスクトレイのみ起動設定。EXE起動時は上記 HKCU Run キーの `--minimized` 登録も参照）
  - `local_http_enabled`（外部連携向けローカル HTTP 機能の有効設定）
- `%APPDATA%\FTBatteryLink\state.json`: 残量取得に成功した LAN 内 IP（検証済み最終 IP）と確認日時。この PC のローカルのみで、外部送信・同期しません
- `%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json`: 同梱の SteamVR（OpenVR）仮想バッテリードライバー（`ftbatterylink`）と共有するローカル一時状態ファイル。`schema_version`、`status`（`ok` / `unset` / `expired` / `stopped`）、残量整数 `soc`（`0`〜`100` または `null`）、更新時刻ミリ秒、失効秒数のみを含み、IP アドレス・ホスト名・FW 版・設定・認証情報は一切含みません。連携無効化・アプリ終了時に停止状態（`soc: null`）へ更新され、アンインストール時に削除されます
- Baballonia の `LocalSettings.json` を最大 1 MiB までローカルで解析し、使用するのは `LastOpenedFaceCamera` キーの値だけです。設定全文・認証情報を保存しません
- バックアップ（将来の許可パッチ用基盤のみ）: `backups/` ローカル。リポジトリに含めません

## ネットワーク・ローカルアクセス

- LAN 内機器（私用ネットワーク範囲のみ解決されるホスト。ループバックは拒否）の `GET /` 先頭 256 バイトのみ。リダイレクトは追跡しません
- Baballonia の設定ファイル `LocalSettings.json`（ローカルファイル読み取りのみ・ネットワーク送信なし）から `LastOpenedFaceCamera` キーの値だけを読みます
- XSOverlay のローカル WebSocket `ws://localhost:42070`（通知送信のみ）
- SteamVR（OpenVR）ドライバー登録状態の確認・登録: GUI は `%LOCALAPPDATA%\openvr\openvrpaths.vrpath` を読み取り専用で参照して `ftbatterylink` の登録状態のみを表示します。セットアップおよびアンインストール時のみ、SteamVR 公式の `vrpathreg.exe` で同梱ドライバーフォルダーを登録・解除します（ドライバー自身は一切のネットワーク通信を行わず、上記のローカル状態ファイルのみを読み取ります）
- ローカル HTTP（外部連携向け・任意・既定 OFF）: 有効時のみ `127.0.0.1:42137` の `GET /ft` に対し取得済み残量整数（`0`〜`100`）または `null` のみを、`GET /icon.png` に対し同梱アプリアイコン PNG のみを応答します（設定・IP・FW 版・認証情報は返しません）。不正な `Host`・パスおよび外部 `Origin` を拒否し、無効化・終了時にポートを解放します
- 公式Discordと更新ガイド（Notion）はボタンを押したときだけ既定のブラウザーで開きます。URL に機器情報や設定は含めません。リンク先への通信はブラウザーが行います。
- MDNS 名前解決: 機器ページに `window.__MDNS` がある場合のみ、OS の標準名前解決（`socket.getaddrinfo("<name>.local", ...)`）を単発で実行します（ネットワークスキャンや自動書き込みは行いません）
- 設定画面のブラウザ起動: 「本体設定画面を開く」ボタンを押したときのみ、検証済み LAN 内 IP のルートページ（`http://<verified_ip>:<device_port>/`、`/ota` は不使用）を既定のブラウザで開きます
- OS テーマ読み取り: テーマ設定が `system` の場合のみ、`HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize\AppsUseLightTheme` を読み取り専用で参照します

---

# Privacy Policy

[README](../README.en.md) | [日本語](#プライバシー方針) | English

## Information Not Collected

- The app does not collect or send usage statistics or telemetry.
- Video streams, full device settings, and credentials (tokens or passwords) are never fetched or stored
- Personal IP addresses and personal file paths are never hardcoded in source code or the repository

## Information Stored Locally

- `%APPDATA%\FTBatteryLink\settings.json`: stores no secrets or credentials, and persists the following application settings (`baballonia_settings_path` may contain a local file path, and `device_host` may contain a manually entered LAN IP/hostname, so inspect before sharing):
  - `language` (UI language)
  - `theme` (GUI theme: `system` / `dark` / `light`)
  - `device_host`, `device_port` (manual target host and port)
  - `use_baballonia_detection`, `baballonia_settings_path` (Baballonia auto-discovery toggle and settings file path)
  - `thresholds`, `reenable_at` (notification thresholds and re-enable level)
  - `fetch_interval_seconds`, `display_interval_seconds`, `expire_seconds` (fetch, display refresh, and expiry intervals)
  - `xsoverlay_ws_url` (loopback WebSocket URLs only)
  - `wrist_battery_display` (legacy unused flag kept for schema compatibility)
  - `openvr_driver_enabled` (SteamVR virtual battery link toggle, default ON)
  - `auto_start` (saved preference. The EXE reads the shared `FTBatteryLink` entry in `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` at startup)
  - `auto_start_minimized` (start minimized to system tray on auto-start; the EXE also reads `--minimized` from that HKCU Run entry at startup)
  - `local_http_enabled` (optional local HTTP endpoint toggle for external tools)
- `%APPDATA%\FTBatteryLink\state.json`: stores the last LAN IPv4 that succeeded in reading battery state (verified last IP) and verification timestamp locally on this PC only; never sent or synced externally
- `%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json`: local state file shared with the bundled SteamVR (OpenVR) virtual battery driver (`ftbatterylink`). Contains only `schema_version`, `status` (`ok` / `unset` / `expired` / `stopped`), integer `soc` (`0`–`100` or `null`), epoch-ms timestamp, and TTL seconds—never device IPs, hostnames, firmware versions, settings, or credentials. Marked `stopped` (`soc: null`) on disable or exit and deleted on uninstall
- Baballonia's `LocalSettings.json` is parsed locally up to 1 MiB, reading only `LastOpenedFaceCamera`; full settings and credentials are never stored
- Backups (foundation only for any future authorized patch): stored locally in `backups/` and excluded from the repository

## Network & Local Access

- Reads only the first 256 bytes of `GET /` on the LAN device (hosts resolving exclusively to private LAN IPv4 ranges; loopback rejected). Redirects are never followed
- Reads only `LastOpenedFaceCamera` from Baballonia's local `LocalSettings.json` (local file read only; no network transmission)
- Connects to XSOverlay's local WebSocket `ws://localhost:42070` (sending notifications only)
- SteamVR (OpenVR) driver registration check & setup: the GUI performs a read-only check of `%LOCALAPPDATA%\openvr\openvrpaths.vrpath` to display whether `ftbatterylink` is registered. Only setup and uninstall invoke SteamVR's official `vrpathreg.exe` to register or unregister the bundled driver folder (the driver itself performs zero network access and reads only the local state file above)
- Local HTTP (for external tools, optional, default OFF): when enabled, responds only on `127.0.0.1:42137` with the cached battery integer (`0`–`100`) or `null` for `GET /ft`, and the bundled app icon PNG for `GET /icon.png` (never exposes settings, IPs, firmware versions, or credentials). Invalid `Host`/paths and external `Origin`s are rejected, and the port is released on disable or exit
- The official Discord and update guide (Notion) open in your default browser only when you select their buttons. The browser contacts the linked site. The URLs contain no device data or settings.
- mDNS name resolution: when `window.__MDNS` is present, performs a single-shot OS name resolution (`socket.getaddrinfo("<name>.local", ...)`) without scanning or writing records
- Device settings page launch: only when you click **Open device settings page**, opens the root page of the verified LAN IP (`http://<verified_ip>:<device_port>/`; never `/ota`) in your default browser
- OS theme lookup: when theme is set to `system`, performs a read-only lookup of `HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize\AppsUseLightTheme`
