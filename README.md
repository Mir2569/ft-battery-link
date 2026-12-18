# FT Battery Bridge（仮称）

[English](README.en.md) | 日本語

NareFace（ナレトラ）の電池残量とファームウェア版を、XSOverlay の公式 WebSocket API と連携して表示する非公式個人アプリです。Windows 10/11 x64。正式名称は保留しています。

> 非公式アプリです。NareMotion / XSOverlay / Valve の承認・支援ではありません。

> [!IMPORTANT]
> Windows 10/11 x64 専用です。macOS / Linux は対応していません（トレイ常駐・HKCU Run キーなど Windows 専用 API を使用します）。EXEはPython不要、ソース実行は Python 3.12 が必要です。

## 画面イメージ（参考）

| 状態・詳細（ダーク） | 設定（ライト） |
| --- | --- |
| ![状態・詳細タブ（ダークテーマ）](docs/images/screenshot-ja-dark.png) | ![設定タブ（ライトテーマ）](docs/images/screenshot-ja-light-settings.png) |

> ※合成データによる参考画面です（実機 IP や個人設定は含みません）。

## 機能

- 接続先自動検出: Baballonia の設定ファイル `LocalSettings.json`（アプリの標準保存場所 `%APPDATA%\ProjectBabble\ApplicationData`）の `LastOpenedFaceCamera` からカメラURLのホストのみ抽出。最大1 MiBのJSONをローカルで解析し、設定全文や認証情報は保存しない。映像は読まない。LAN外解決されるホスト・認証情報入りURL・デバイスパスは拒否
- 手動指定: LAN内のIPまたはホスト名（自動検出より先に尊重。ループバックは接続先として拒否）
- MDNS設定名表示: 機器ページの `window.__MDNS` を表示（マーカー未検出と空名を区別）。短名（例 `nareface`）は mDNS 標準形として `.local` を一度だけ補って解決し、既に `.local` の名前は二重付加しない。解決結果とIP一致状態を別表示（失敗・不一致は「消失」と断定しない）
- 検証済みIP: 残量取得に成功した接続先IPをローカルのみ記憶（`%APPDATA%\FTBatteryBridge\state.json`）。自動検出で接続先が得られない場合は記憶したIPへ自動フォールバック。設定画面ボタンで機器のルートページ（`/` のみ・`/ota` は使用しない）を開ける
- FW更新後の設定名案内: 版変更時に設定名が空または変更されていた場合のみ、復旧案内を1回通知
- 残量表示: 機器の `/` ルートページ先頭256バイトから `window.__SOC`（0〜100整数検証）と `window.__VER` を独立抽出。版が欠落しても残量を表示
  - 固定URLが先頭256バイトにない場合も、0〜100の整数残量と有効な `window.__MDNS`（空文字を含む）の代入が両方確認できれば識別します。FW版は不要です。
  - 残量の数字が256バイト目で終わる場合は、続きの桁があるか判断できないため、その値で表示更新や通知を行いません。
- 常時サンプリング: 30秒取得・15秒表示更新・75秒失効（XSOverlay 停止中も取得・表示更新・失効は継続し、通知のみ休止）
- 閾値通知: 20/10/5% で各段階一度だけ無音通知、25%以上で再有効化。XSOverlay 停止中は休止、復帰時に再開。`SendNotification` には本アプリのオリジナルアイコン（`useBase64Icon`、読み込み失敗時はアイコンなしでフォールバック）を付与
- FW 確認: 現在版・確認済み最新版・確認日時・手動確認・任意の24時間ごと確認（既定OFF）。出典確認済み情報のみ最新版として扱い、公式根拠がない場合は「確認できません」を表示
- 日英GUI: システム連動/ダーク/ライトのテーマ切替、大きく色分けされた残量数値と閾値マーカー付きバッテリーゲージ、接続・XSOverlay・手首表示状態、最終更新、選択中タブを大きく強調した状態・詳細/設定の2タブ構成、FW欄、閾値変更、接続/通知テスト、設定保存、診断、自作の顔＋バッテリーモチーフのウィンドウ/トレイ/アプリアイコン
- 互換ローカルHTTP提供（任意・既定OFF）: 有効時のみ `127.0.0.1:42137` の `GET /ft` に取得済み残量整数（`0`〜`100`）または `null`（未取得・失効・接続先切替中）だけを返し、あわせて `GET /icon.png` で本アプリのオリジナルアイコン PNG を返す（`/icon.png` へのアクセスは機器通信・通知や `HTTP_ACTIVE` 状態に影響しない）。IP・設定・FW版・認証情報は含めない。単体では手首一覧に追加しない
- トレイ常駐・多重起動防止・任意の自動起動（既定OFF）

## 表示に関する重要な保留事項

- **手首の既存電池一覧への FT 追加は保留**です。XSOverlay 公式 WebSocket API にはカスタム電池を電池一覧に追加するコマンドが存在しません（開発者資料を確認。読み取り専用の `RequestDeviceInformation` のみ）。ローカルパッチは Steam Subscriber Agreement により Valve の書面同意なしには改変・配布ができないため適用しません。独立パネルや通知だけでは仕様上の達成とは扱いません。日英の問い合わせ文を作成しています（未送信）。

## プロジェクト構成

- `src/ft_battery_bridge/config.py`: 設定の保存・読み出し（`%APPDATA%\FTBatteryBridge`。秘密を含めない）
- `discovery.py`: Baballonia の `LocalSettings.json`（`LastOpenedFaceCamera`）からホストのみ抽出
- `mdns.py`: MDNS設定名の名前解決（短名に `.local` を一度だけ補う。二重付加しない）
- `state.py`: 検証済み最終IPのローカルのみ記憶（`state.json`。外部送信しない）
- `fetch.py`: LAN内機器の `GET /` 先頭256バイトのみ。リダイレクト・ループバック・別機器を拒否
- `soc.py`: `window.__SOC` / `__VER` / `__MDNS` の独立抽出と検証（単一の真実装）
- `version.py`: 版番号の解析と比較（単一の真実装）
- `engine.py`: サンプリング（30秒取得・75秒失効）と接続先選択（手動優先・検証済みIPフォールバック）
- `notify.py`: 閾値状態機械、FW更新後の設定名変更/空名の1回通知
- `fw.py`: 出典確認済みレジストリによるFW確認（空レジストリは「確認できません」表示）
- `xsoverlay.py`: XSOverlay 公式 WebSocket（通知のみ。手首一覧追加は保留）
- `local_http.py`: 互換用のローカル限定 HTTP サーバー（任意・既定OFF、`127.0.0.1:42137/ft` で残量整数または `null`、`127.0.0.1:42137/icon.png` でアプリアイコン PNG のみ）
- `gui.py`: 日英GUI（システム連動/ダーク/ライトテーマ・カスタム残量ゲージ・タブ切替）・トレイ常駐（optional）・設定画面ボタン
- `icons.py`: オリジナルアイコン生成（汎用「顔＋バッテリー」のウィンドウ/EXE用ICO・PNG、残量連動トレイアイコン）
- `assets/`: 自作アプリアイコン（`app_icon.ico` / `app_icon.png`）
- `i18n.py`: 日英文字列表（公開文書にローカル情報を含めない）
- `single_instance.py`: 多重起動防止（Windows named mutex）
- `auto_start.py`: 任意の自動起動（ユーザーが明示的にONにしたときのみHKCU Runを操作）
- `patch_guard.py`: バックアップ・ハッシュ照合復元・未知版停止の基盤（パッチ適用自体は保留。現環境に適用しない）

## 導入手順

1. `FT-Battery-Bridge-Setup.exe`（推奨）を開き、個人開発の非公式アプリである旨とMITライセンスを確認して、インストール先を選びます（既定は `%LocalAppData%\Programs\FT Battery Bridge`）。
2. ショートカットと自動起動を選びます。初回はスタートメニューへの追加と完了後の起動がON、デスクトップへの追加と自動起動がOFFです。
3. 「設定」タブを開き、初めて「設定を保存」を押した時に設定ファイル `%APPDATA%\FTBatteryBridge\settings.json` が作成される
4. 接続先を自動検出できない場合は「設定」タブの手動ホスト欄にLAN内IPまたはホスト名を入力して保存する。空欄で自動検出に戻る
5. 右上の言語ボタンで日英を切り替える。閾値は0〜99の整数をカンマで区切る。再通知を有効にする残量は最大閾値を超えるよう自動調整される
6. ×でトレイに格納し、アイコンのメニューから再表示・終了する。トレイが使えない場合は×で終了する。自動起動の登録はEXE版のみ

**ポータブル版** を使う場合は `FT-Battery-Bridge-Portable.zip` を保存先に丸ごと展開し、`ft-battery-bridge.exe` を実行します。移動前に自動起動をOFFにして保存し、移動後に再度ONにして保存してください。両版は設定を共有し、自動起動に登録できるEXEは1つです。チェック欄は現在のEXEのRun登録を示し、Windowsのスタートアップ画面での無効化は反映しません。

<details>
<summary>SHA256の照合（任意）</summary>

実行前にPowerShellで次のコマンドを実行し、`SHA256SUMS.txt` の同じファイル名の行と比較できます。ポータブル版はファイル名をZIPに置き換えます。不一致の場合は実行しないでください。

```powershell
Get-FileHash .\FT-Battery-Bridge-Setup.exe -Algorithm SHA256
```

</details>

画面だけ確認する場合は `ft-battery-bridge.exe --preview` で起動する。機器・XSOverlayへの接続と設定保存は無効になり、×で終了する。

### 互換ローカル HTTP 機能のセットアップ・無効化（任意・既定 OFF）

対応する互換表示側（`http://127.0.0.1:42137/ft` や `http://127.0.0.1:42137/icon.png` を参照する同一 PC 上の表示クライアント）がある環境向けの機能です。本機能単体では XSOverlay の手首一覧に項目を追加せず、XSOverlay 本体の改変や非公式パッチの同梱・適用も行いません。

- **有効化・旧ブリッジからの移行**: 同じ `127.0.0.1:42137` を使う旧ブリッジ等を先に終了してから、「設定」タブの「互換ローカルHTTP提供」チェックを ON にして「設定を保存」を押します
- **Baballonia 設定パスの補足**: Baballonia の標準保存先（`%APPDATA%\ProjectBabble\ApplicationData\LocalSettings.json`）と異なる場所で運用している場合は、`settings.json` の `baballonia_settings_path` にパスを設定するか、「設定」タブの「手動ホスト」欄を指定してください
- **無効化**: 「設定」タブのチェックを OFF にして「設定を保存」を押すと即座に待ち受けを停止し、ポート `42137` を解放します（アプリ終了時にも解放されます）
- **状態表示の見方**:
  - `読み取り待ち`: 待ち受け中だが最近の `GET /ft` 読み取りがない状態
  - `最近の読み取りあり（HMD表示は別途確認）`: `GET /ft` への応答成功を示す表示であり、HMD 内の実際の描画確認とは区別しています
  - `ポート競合`: 他プロセスが `42137` を使用中の状態。通常の残量取得・WebSocket 通知はそのまま継続します

## 更新・復旧・削除

- インストール版はトレイから終了後、新しいセットアップを実行すると保存先と設定を引き継ぎます。削除はWindowsの「設定」→「アプリ」→「FT Battery Bridge」→「アンインストール」で行います。ショートカットとこのEXEの自動起動登録を解除し、共有の設定と接続履歴を削除するか選べます。
- ポータブル版の更新はトレイから終了後、新しいZIPの展開内容でフォルダ一式を入れ替えます。
- 復旧: 設定が破損した場合は `settings.json` を削除すると既定値で再起動する
- ポータブル版の削除は自動起動をOFFにして保存し、終了後に展開先を削除します。`%APPDATA%\FTBatteryBridge` は他のコピーで利用しない場合に限り削除してください。

## トラブルシューティング

- 「接続失敗」と表示される → 接続先の入力誤り、LAN外へ解決されるホスト、機器の電源オフ・未到達などが原因です。機器のIPや Baballonia 設定を確認してください（手動指定は自動検出より優先）
- 自動検出が動作しない → Baballonia 未インストール、または `LastOpenedFaceCamera` が空。Baballonia で Face Camera を一度開くか、`device_host` を手動指定する
- 残量が「-」・データ失効 → 機器電源オフや通信障害。アプリは「消失」と断定せず、通信成功で自動復帰する
- 「名前解決: 失敗」→ OSの名称解決対応は環境依存で、失敗は機器消失を意味しません。手動IP指定で直接接続できます
- 通知が発火しない → XSOverlay 停止中は休止します。XSOverlay 起動で自動的に再開
- FWが「確認できません（…）」と表示される → 出典確認済み情報がない、または確認情報が古い・形式不一致等のためです（公式の機械可読な最新版情報源は未確認）。未確認版を最新版として扱わない仕様上の正常動作です
- 「ローカルHTTP: ポート競合」→ 旧ブリッジなど別のプロセスが `127.0.0.1:42137` を使用中です。競合プロセスを終了したうえで再度「設定を保存」してください（通常の残量取得・通知は継続します）
- 設定破損 → `settings.json` を削除すると既定値で再起動します
- 診断文を Issue 等に共有する前に、個人IP・メールアドレス・個人パス・認証情報が含まれていないか確認してください

## 開発・ビルド

```
python -m venv .venv
.venv\Scripts\activate      # PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest tests -q
# Inno Setup 6.4以降の6系の ISCC.exe をPATHに追加。ZIPのみなら --portable-only を指定
python scripts/build.py   # dist/ にセットアップ・ポータブルZIP・SHA256SUMS.txt
```

## プライバシー

利用統計なし。アクセスするのはローカルの Baballonia 設定ファイル `LocalSettings.json`（`LastOpenedFaceCamera` の読み取りのみ）、LAN内機器の `GET /` 先頭256バイト、およびローカル XSOverlay WebSocket のみです。映像・設定全文・認証情報を取得/保存しません。互換ローカルHTTPを明示的に有効化した場合のみ、同一PC上の他アプリ・許可されたローカル表示ブラウザから `http://127.0.0.1:42137/ft` で残量数値（`0`〜`100` または `null`）と `http://127.0.0.1:42137/icon.png` でアプリアイコン PNG のみ参照でき、外部サイト（`https://` や非ローカル `http://`）の `Origin`、不正な `Host`・パス、IP・設定・FW版などの情報は一切公開しません。詳細: [docs/privacy.md](docs/privacy.md)

## 調査報告・ライセンス

- 規約・API調査: [docs/investigation.md](docs/investigation.md)（確認日・根拠URL・引用・判断理由・未確認点）
- 第三者ライセンス: [docs/third_party_licenses.md](docs/third_party_licenses.md)
- 本アプリコード: MIT（LICENSE）

## 未測定項目

実機NareFaceへの接続、HMD共存、長時間負荷と映像への影響、PythonなしPCでの実動作（EXEの実行確認）、アンインストールは未測定です。検証は合成データによる隔離テストのみ実施済み。
