# FT Battery Bridge（仮称）

[English](README.en.md) | 日本語

NareFace（ナレトラ）の電池残量とファームウェア版を、XSOverlay の公式 WebSocket API と連携して表示する非公式個人アプリです。Windows 10/11 x64。正式名称は保留しています。

> 非公式アプリです。NareMotion / XSOverlay / Valve の承認・支援ではありません。

> [!IMPORTANT]
> Windows 10/11 x64 専用です。macOS / Linux は対応していません（トレイ常駐・HKCU Run キーなど Windows 専用 API を使用します）。EXEはPython不要、ソース実行は Python 3.12 が必要です。

## 機能

- 接続先自動検出: Baballonia の設定ファイル `LocalSettings.json`（アプリの標準保存場所 `%APPDATA%\ProjectBabble\ApplicationData`）の `LastOpenedFaceCamera` からカメラURLのホストのみ抽出。最大1 MiBのJSONをローカルで解析し、設定全文や認証情報は保存しない。映像は読まない。LAN外解決されるホスト・認証情報入りURL・デバイスパスは拒否
- 手動指定: LAN内のIPまたはホスト名（自動検出より先に尊重。ループバックは接続先として拒否）
- MDNS設定名表示: 機器ページの `window.__MDNS` を表示（マーカー未検出と空名を区別）。短名（例 `nareface`）は mDNS 標準形として `.local` を一度だけ補って解決し、既に `.local` の名前は二重付加しない。解決結果とIP一致状態を別表示（失敗・不一致は「消失」と断定しない）
- 検証済みIP: 残量取得に成功した接続先IPをローカルのみ記憶（`%APPDATA%\FTBatteryBridge\state.json`）。自動検出で接続先が得られない場合は記憶したIPへ自動フォールバック。設定画面ボタンで機器のルートページ（`/` のみ・`/ota` は使用しない）を開ける
- FW更新後の設定名案内: 版変更時に設定名が空または変更されていた場合のみ、復旧案内を1回通知
- 残量表示: 機器の `/` ルートページ先頭256バイトから `window.__SOC`（0〜100整数検証）と `window.__VER` を独立抽出。版が欠落しても残量を表示
  - 残量の数字が256バイト目で終わる場合は、続きの桁があるか判断できないため、その値で表示更新や通知を行いません。
- XSOverlay 稼働時: 30秒取得・15秒表示更新・75秒失効
- 閾値通知: 20/10/5% で各段階一度だけ無音通知、25%以上で再有効化。XSOverlay 停止中は休止、復帰時に再開
- FW 確認: 現在版・確認済み最新版・確認日時・手動確認・任意の24時間ごと確認（既定OFF）。出典確認済み情報のみ最新版として扱い、公式根拠がない場合は「確認できません」を表示
- 日英GUI: 残量バー、接続・XSOverlay・手首表示状態、最終更新、FW欄、閾値変更、接続/通知テスト、設定保存、診断
- トレイ常駐・多重起動防止・任意の自動起動（既定OFF）

## 表示に関する重要な保留事項

- **手首の既存電池一覧への FT 追加は保留**です。XSOverlay 公式 WebSocket API にはカスタム電池を電池一覧に追加するコマンドが存在しません（開発者資料を確認。読み取り専用の `RequestDeviceInformation` のみ）。ローカルパッチは Steam Subscriber Agreement により Valve の書面同意なしには改変・配布ができないため適用しません。独立パネルや通知だけでは仕様上の達成とは扱いません。日英の問い合わせ文を作成しています（未送信）。

## プロジェクト構成

- `src/ft_battery_bridge/config.py`: 設定の保存・読み出し（`%APPDATA%\FTBatteryBridge`。秘密を含めない）
- `discovery.py`: Baballonia の `LocalSettings.json`（`LastOpenedFaceCamera`）からホストのみ抽出
- `mdns.py`: MDNS設定名の名前解決（短名に `.local` を一度だけ補う。二重付加しない）
- `state.py`: 検証済み最終IPのローカルのみ記憶（`state.json`。外部送信しない）
- 固定URLが先頭256バイトにない場合も、0〜100の整数残量と有効な `window.__MDNS`（空文字を含む）の代入が両方確認できれば識別します。FW版は不要です。
- `fetch.py`: LAN内機器の `GET /` 先頭256バイトのみ。リダイレクト・ループバック・別機器を拒否
- `soc.py`: `window.__SOC` / `__VER` / `__MDNS` の独立抽出と検証（単一の真実装）
- `version.py`: 版番号の解析と比較（単一の真実装）
- `engine.py`: サンプリング（30秒取得・75秒失効）と接続先選択（手動優先・検証済みIPフォールバック）
- `notify.py`: 閾値状態機械、FW更新後の設定名変更/空名の1回通知
- `fw.py`: 出典確認済みレジストリによるFW確認（空レジストリは「確認できません」表示）
- `xsoverlay.py`: XSOverlay 公式 WebSocket（通知のみ。手首一覧追加は保留）
- `gui.py`: 日英GUI・トレイ常駐（optional）・設定画面ボタン
- `i18n.py`: 日英文字列表（公開文書にローカル情報を含めない）
- `single_instance.py`: 多重起動防止（Windows named mutex）
- `auto_start.py`: 任意の自動起動（ユーザーが明示的にONにしたときのみHKCU Runを操作）
- `patch_guard.py`: バックアップ・ハッシュ照合復元・未知版停止の基盤（パッチ適用自体は保留。現環境に適用しない）

## 導入手順

1. ZIP（`ft-battery-bridge.zip`）と `SHA256SUMS.txt` を取得し、SHA256照合する
2. lib を含むZIP全体を解凍して `ft-battery-bridge.exe` を実行する（Python不要）
3. 初めて「設定を保存」を押した時に設定ファイル `%APPDATA%\FTBatteryBridge\settings.json` が作成される
4. 接続先を自動検出できない場合は 手動ホスト欄にLAN内IPまたはホスト名を入力して保存する。空欄で自動検出に戻る
5. 言語ボタンで日英を切り替える。閾値は0〜99の整数をカンマで区切る。再通知を有効にする残量は最大閾値を超えるよう自動調整される
6. ×でトレイに格納し、アイコンのメニューから再表示・終了する。トレイが使えない場合は×で終了する。自動起動の登録はEXE版のみ

画面だけ確認する場合は `ft-battery-bridge.exe --preview` で起動する。機器・XSOverlayへの接続と設定保存は無効になり、×で終了する。

## 更新・復旧・削除

- 更新: 新しいZIPをSHA256照合して展開し、アプリ終了後に lib とライセンスを含む展開先一式を入れ替える
- 復旧: 設定が破損した場合は `settings.json` を削除すると既定値で再起動する
- 削除: EXEを削除し、`%APPDATA%\FTBatteryBridge` を削除する。自動起動をONにしていた場合は、アプリ内のチェックをOFFにしてから削除する（HKCU の Run キー `FTBatteryBridge` 値が削除される）

## トラブルシューティング

- 接続失敗（「LAN内IPv4に解決できない」）→ 接続先タイプミス、またはLAN外解決。機器のIP・Baballonia設定を確認する（手動指定は自動検出より優先）
- 自動検出が動作しない → Baballonia 未インストール、または `LastOpenedFaceCamera` が空。Baballonia で Face Camera を一度開くか、`device_host` を手動指定する
- 残量が「-」・データ失効 → 機器電源オフや通信障害。アプリは「消失」と断定せず、通信成功で自動復帰する
- 「名前解決: 失敗」→ OSの名称解決対応は環境依存で、失敗は機器消失を意味しません。手動IP指定で直接接続できます
- 通知が発火しない → XSOverlay 停止中は休止します。XSOverlay 起動で自動的に再開
- FWが「確認できません」→ 出典確認済み情報なし（公式の機械可読な最新版情報源は未確認）。未確認版を最新版として扱わない仕様上の正常動作です
- 設定破損 → `settings.json` を削除すると既定値で再起動します
- 診断文を Issue 等に共有する前に、個人IP・メールアドレス・個人パスが含まれていないか確認してください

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
