# CHANGELOG

## 未リリース / Unreleased

- #51, #52 GUI イベントループの例外耐性向上、64bit `HWND` 対応、自動起動ロールバック精度改善、多重起動時の既存ウィンドウ復元、トレイメニュー・`status_line`・動的ラベルの言語切替追従、動的折り返し幅と `0%` ゲージマーカー修正を実施。Improved GUI event-loop resilience, 64-bit `HWND` handling, auto-start failure rollback, single-instance window activation, language switching for tray menu / `status_line` / dynamic labels, dynamic label wrapping, and `0%` gauge markers.
- #47, #48, #53, #54 機器取得のチャンク負サイズ/全体デッドライン・`soc.py` 境界強化、ローカル HTTP の `Origin: null` PNA 非付与・Keep-Alive/未定義メソッド・同時接続制御、ポーリング毎秒 DNS 削減・`reenable_at` 復帰・BOM/一時ファイル/FW/バージョン/通知修正、XSOverlay 終了時タスク回収・`patch_guard` 検証強化を実施。Hardened device fetch chunk/deadline and `soc.py` boundaries, tightened local HTTP `Origin: null` PNA, Keep-Alive, unknown methods and concurrency, reduced per-second host detection/DNS polling, restored `reenable_at` on threshold changes, fixed BOM/temp-file/FW/version/notifier edge cases, and improved XSOverlay task cleanup and `patch_guard` verification.
- #42 正式名称を FT Battery Link に決定。旧インストーラー版はデータを残して削除し、新版の初回通常起動で設定と機器情報を移行します。自動起動は再選択してください。Renamed the app to FT Battery Link. Uninstall the previous installer edition while keeping its data. The first normal launch imports settings and remembered device data. Re-enable auto-start if needed.

- #39 自動起動有効時に最小化状態（タスクトレイのみ）で起動できる設定（`auto_start_minimized`・`--minimized` 登録、トレイ不可時の通常表示フォールバック、インストーラーの既存 `--minimized` 維持・解除対応）を追加。Added an option (`auto_start_minimized` / `--minimized` Run-key registration) to start minimized to the system tray when auto-start is enabled, with a normal-window fallback when tray support is unavailable and installer preservation/removal support.
- #38 日英セットアップとポータブル ZIP を追加。インストール前にショートカットと自動起動の選択を表示し、アンインストール時は保存データがある場合のみ削除を確認。Added a bilingual installer and portable ZIP. Setup shows shortcut and auto-start choices before installation. Uninstall prompts for data removal only when saved data exists.
- #35 XSOverlay 通知（`SendNotification` の `useBase64Icon` / `icon`、失敗時フォールバック付き）および互換ローカル HTTP（`GET /icon.png`、厳格 Host/Origin 検証・`HTTP_ACTIVE` 非影響）でオリジナルアプリアイコンを提供。Attached the original app icon to XSOverlay notifications (`useBase64Icon` / `icon` with safe fallback) and exposed `GET /icon.png` on the optional local HTTP server with the same Host/Origin protections and without affecting `HTTP_ACTIVE`.
- #27–#31 FW 確認不可理由の日英ローカライズ対応、README（日英・参考スクリーンショット追加）・`docs/privacy.md`（英語節追加・設定項目同期）・`docs/third_party_licenses.md`（`six` 追加・PyInstaller ブートローダー記載統一）・`docs/investigation.md`・Issue テンプレート・`CHANGELOG.md` を実仕様に合わせて同期修正。Localized FW verification failure reasons (JA/EN), added reference screenshots to `README.md` / `README.en.md`, and synchronized `docs/privacy.md` (with English section and accurate settings list), `docs/third_party_licenses.md` (`six` and PyInstaller bootloader notes), `docs/investigation.md`, Issue templates, and `CHANGELOG.md`.
- #32 GUI をシステム連動/ダーク/ライトのテーマ切替対応（常時表示ヒーローカード＋閾値マーカー付きカスタム残量ゲージ＋開いているタブ見出しを大きく強調した「状態・詳細」「設定」の2タブ構成）へ刷新し、自作の汎用「顔＋バッテリー」アイコンを作成してウィンドウ・タスクバー・トレイ・EXE アプリアイコンへ設定。Redesigned the GUI with system-following/dark/light theme switching (always-visible hero card, custom threshold-marked battery gauge, and Overview/Settings tabs with enlarged active tab header) and created original face+battery icon assets applied to the window, taskbar, system tray, and EXE.
- #25 既存手首表示互換用に `127.0.0.1:42137` (`GET /ft`) で残量数値のみ返す任意のローカル HTTP 機能（既定 OFF）を追加。Added an optional (default OFF) loopback HTTP server at `127.0.0.1:42137` (`GET /ft`) exposing only the battery integer or `null` for compatible wrist-display clients.
- #44 FW の未確認時や確認中に言語を切り替えても、FW 欄の表示が選択中の言語に揃うよう修正。Firmware labels now follow the selected language before the first check and when a pending result arrives.
- #23 接続失敗中の言語切替で保持残量を維持し、自動起動登録失敗時は `auto_start` 設定を戻すように修正。Preserved retained battery display on language toggle during connection failure and reverted `auto_start` setting when startup registration fails.
- #19 固定URLのない機器ページでも残量と設定名から識別。Recognize device pages by battery and mDNS assignments when the fixed URL is absent.
- （Issue なし / commit 4819790）通信・保存なしで画面を確認できる `--preview` を追加。Added an offline `--preview` GUI mode with network and settings saves disabled (No issue / commit 4819790).
- #16–#18 検証済みIPの保存失敗時も監視と通知を継続。256バイト目で終わる残量の誤通知を防止。UTF-8として読めない設定・状態・FW情報を安全に処理。Monitoring continues if saving the verified IP fails; battery readings cut off at byte 256 are ignored; invalid UTF-8 no longer interrupts startup or firmware checks.
- #11 Windows CI と隔離テストを追加。ZIP に交換可能な pystray とライセンスを同梱。Added offline Windows tests/CI and packaged replaceable `pystray` sources and license texts in the ZIP.
- #4–#9 接続先の切替、LAN・ループバック制限、残量・FW日時・設定の検証、ファイル置換、接続終了を改善。Hardened target selection, LAN/loopback restrictions, SOC/FW timestamp/settings validation, atomic writes, and shutdown.
- #1–#3, #10, #12 設定保存、トレイ復元、通知再試行、言語切替・診断、自動起動のエラー表示を修正。Fixed settings saves, tray controls, notification retries, language toggle/diagnostics, and auto-start error reporting.

## 0.1.0 (2026-12-17)

- 初版（仮称 FT Battery Bridge。正式名称は保留）
- Baballonia の `LocalSettings.json` の `LastOpenedFaceCamera` からホストのみ抽出する自動検出（一次資料裏付け。未確認の HTTP `/face` 要求は廃止）、手動LAN内IP/ホスト指定は自動検出より優先
- `window.__MDNS` 設定名表示（マーカー欠落と空名を区別）。短名は `.local` を一度だけ補って解決（二重付加しない）。名前解決結果とIP一致状態を別表示、失敗を「消失」と断定しない
- 検証済みIPのローカル記憶（`state.json`）と自動検出・解決失敗時の自動フォールバック、機器ルートページを開く設定画面ボタン（`/ota` 不使用）
- FW版変更時に設定名が空・変更されていた場合のみ復旧案内を1回通知
- NareFace 機器の `/` 先頭256バイトから `window.__SOC` / `window.__VER` を独立抽出（版欠落時も残量表示）
- XSOverlay 稼働時: 30秒取得・15秒表示更新・75秒失効。20/10/5% 段階の無音通知（各段階1回、25%以上で再有効化）、停止時休止・復帰時再開
- FW 現在版・確認済み最新版・確認日時・手動確認・任意の24時間ごと確認（既定OFF）。出典確認済みJSONのみ最新版として扱い、公式根拠なしの場合は「確認できません」
- 日英GUI・トレイ常駐・多重起動防止・任意の自動起動・閾値変更・接続/通知テスト・設定保存・診断
- 合成データによる自動テスト（残量境界・版欠落・比較・失効・重複通知・切断復帰・IP変更・未導入・復元 ほか）
- 保留: XSOverlay 手首の既存電池一覧への FT 追加（公式APIに該当コマンドなし。Steam規約上パッチはValveの書面同意が必要ため未適用）
