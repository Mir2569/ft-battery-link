# FT Battery Link

[English](README.en.md) | 日本語

FT Battery Link は、NARE FACIAL TRACKER（ナレトラ）のバッテリー残量と現在のファームウェアバージョンを PC で確認できる非公式アプリです。
タスクトレイに常駐でき、Windows へのサインイン時に自動起動する設定もあります。
XSOverlay を導入している場合はトラッカー一覧からバッテリー残量を表示できます。

[機能と設定](docs/features.md) ｜ [構成・ビルド](docs/structure.md) ｜ [トラブルシューティング](docs/troubleshooting.md) ｜ [NareFace 公式オンラインマニュアル](https://angry-omelet-2c9.notion.site/3d60cdbfcda6801f9644c2cf1063e44e)

## 動作環境と主な機能

Windows 10 / 11（x64）で、PC とナレトラを同じネットワーク（Wi-Fi または有線 LAN）に接続してください。配布版に Python は不要です。

- **PC 表示**　残量と現在のファームウェアバージョンを確認し、更新ガイドを開けます。
- **残量低下の通知**　XSOverlay でお知らせします（初期設定は 20%・10%・5%）。
- **手首表示**　XSOverlay の手首の電池一覧に「FT」アイコンと残量（%）を表示します。

VR 内での通知と手首表示には XSOverlay と SteamVR を使います。同梱ドライバーの登録が必要なのは[手首表示](docs/features.md#手首のバッテリー表示)だけです。

本アプリは個人開発で、NareMotion / XSOverlay / Valve の承認・支援を受けていません。

## 画面イメージ（参考）

| 状態・詳細（ダーク） | 設定（ライト） |
| --- | --- |
| ![状態・詳細タブ（ダークテーマ）](docs/images/screenshot-ja-dark.png) | ![設定タブ（ライトテーマ）](docs/images/screenshot-ja-light-settings.png) |

> ※合成データによる参考画面です（実機 IP や個人設定は含みません）。

## セットアップ手順

[Releases](https://github.com/Mir2569/ft-battery-link/releases) から、用途に合わせて **インストーラー版（推奨）** または **ポータブル版** のどちらかを選んで導入します。

### インストーラー版（推奨）

1. `FT-Battery-Link-Setup.exe` を開き、言語を選んで案内と MIT ライセンスを確認します。
2. インストール先（既定は `%LocalAppData%\Programs\FT Battery Link`）とオプションを選びます。初回はスタートメニューへの追加と SteamVR 仮想バッテリードライバーの登録がオン、デスクトップへの追加と自動起動がオフです。
3. 選択内容を確認し、「インストール」を押します。完了画面でアプリを起動するか選び（既定はオン）、「完了」を押します。手首表示用ドライバーの登録時に XSOverlay や SteamVR が起動していた場合は、両方を再起動して XSOverlay の手首の電池一覧を確認してください。

**アンインストール**　Windows の「設定」→「アプリ」で「FT Battery Link」を探し、「アンインストール」を選びます。同梱の SteamVR 仮想バッテリードライバーの登録および一時状態ファイルも自動で解除・削除されます。ポータブル版を引き続き使う場合は、設定と記憶した機器のアドレスを削除するか聞かれたら「いいえ」を選びます。

SteamVR が別ドライブにある場合も、OpenVR の設定からインストール先を探します。ドライバーの登録・解除に失敗した場合は、画面に表示されたコマンドを SteamVR の `bin\win64` フォルダーでコマンドプロンプトから実行してください。

> セットアップやアンインストールで起動中の案内が出たら、タスクトレイのアイコンから「終了」を選び、案内画面の「OK」で続行します。通常、ウィンドウの「×」ではトレイに格納されます。

### ポータブル版

- **起動**　`FT-Battery-Link-Portable.zip` を専用フォルダーにすべて展開し、同梱フォルダーを残したまま `ft-battery-link.exe` を開きます。
- **手首表示（任意）**　初回に[ドライバーを登録](docs/features.md#ポータブル版のドライバー登録)します。登録時に XSOverlay や SteamVR が起動していた場合は両方を再起動します。
- **移動**　自動起動をオフにして「設定を保存」を押し、終了します。SteamVR ドライバーを登録している場合は先に `vrpathreg.exe removedriver "<旧展開先>\driver\ftbatterylink"` で解除し、フォルダーごと移動した後、必要に応じて新しい場所で再登録・自動起動の有効化を行います。
- **削除**　自動起動をオフにして保存し、終了します。SteamVR ドライバーを登録している場合は `vrpathreg.exe removedriver "<展開先>\driver\ftbatterylink"` で解除してから展開先を削除します。共有データも不要なら、`%APPDATA%\FTBatteryLink` 内の `settings.json`・`state.json` と `%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json` を削除します。

### 初回起動・初期設定

両版で設定を共有します。自動起動に登録できるのはどちらか一方です。トレイ格納中にショートカット等から再度起動すると、既存のウィンドウが前面に復元されます。

通常は Baballonia の設定ファイルから接続先を自動検出します。機器が見つからないときは「設定」→「手動ホスト」に機器の LAN 内 IP アドレスかホスト名を入力し、「設定を保存」を押します。空欄で保存すると自動検出に戻ります。

接続先が変わると、新しい残量を取得するまで手首表示用の残量を SteamVR に送信しません。

<details>
<summary>SHA-256 の照合（任意）</summary>

ダウンロード先で PowerShell を開き、次のコマンドの Hash 欄と GitHub Releases の「Assets」で同じファイル名の横からコピーした SHA-256 値を比較します。ポータブル版ではファイル名を `FT-Battery-Link-Portable.zip` に変更します。一致しない場合は実行しないでください。

```powershell
Get-FileHash .\FT-Battery-Link-Setup.exe -Algorithm SHA256
```

</details>

[変更履歴](CHANGELOG.md) ｜ [プライバシー](docs/privacy.md) ｜ [規約・API 調査](docs/investigation.md) ｜ [第三者ライセンス](docs/third_party_licenses.md) ｜ [MIT ライセンス](LICENSE)
