# FT Battery Link

[English](README.en.md) | 日本語

NareFace（ナレトラ）のバッテリー残量とファームウェアのバージョンを確認できるアプリです。

- **手首のバッテリー表示** — XSOverlayの手首の電池一覧に「FT」と残量（%）が表示されます。
- **バッテリー残量通知** — 指定した残量になるとXSOverlayでお知らせします。初期設定は20%、10%、5%です。
- **ファームウェア情報** — 現在のバージョンを確認し、更新ガイドを開けます。

**手首に「FT」を表示するには**、インストール時にSteamVRドライバーの登録をオンのままにします。ポータブル版では[初回にドライバーを登録](docs/features.md#手首のバッテリー表示)してください。アプリの「設定」→「オプション」→「XSOverlayの手首にバッテリー残量を表示する」は初期設定でオンです。変更したら「設定を保存」を押します。

接続先を変更した場合や自動検出先が変わった場合、新しい残量を取得するまで手首への数値の送信を停止します。

**Windows 10/11 x64 専用・Python 不要**。個人開発の非公式アプリで、NareMotion / XSOverlay / Valve の承認・支援は受けていません。

[機能と設定](docs/features.md) ｜ [構成・ビルド](docs/structure.md) ｜ [トラブルシューティング](docs/troubleshooting.md) ｜ [NareFace 公式オンラインマニュアル](https://angry-omelet-2c9.notion.site/3d60cdbfcda6801f9644c2cf1063e44e)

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
3. 選択内容を確認し、「インストール」を押します。完了画面でアプリを起動するか選び（既定はオン）、「完了」を押します。SteamVR や XSOverlay の起動中に導入した場合は、一度それぞれを再起動すると手首の電池一覧へ反映されます。

**アンインストール**　Windows の「設定」→「アプリ」で「FT Battery Link」を探し、「アンインストール」を選びます。同梱の SteamVR 仮想バッテリードライバーの登録および一時状態ファイルも自動で解除・削除されます。ポータブル版を引き続き使う場合は、設定と記憶した機器のアドレスを削除するか聞かれたら「いいえ」を選びます。

SteamVR が別ドライブにある場合も、OpenVR の設定からインストール先を探します。ドライバーの登録・解除に失敗した場合は、画面に表示されたコマンドを SteamVR の `bin\win64` フォルダーでコマンドプロンプトから実行してください。

> セットアップやアンインストールで起動中の案内が出たら、タスクトレイのアイコンから「終了」を選び、案内画面の「OK」で続行します。通常、ウィンドウの「×」ではトレイに格納されます。

### ポータブル版

- **起動**　`FT-Battery-Link-Portable.zip` を専用フォルダーにすべて展開し、同梱フォルダーを残したまま `ft-battery-link.exe` を開きます。
- **手首表示（任意）**　ポータブル版で XSOverlay の手首電池一覧にも FT を表示する場合は、SteamVR 付属の `vrpathreg.exe` で `vrpathreg.exe adddriver "<展開先>\driver\ftbatterylink"` を一度実行し、SteamVR と XSOverlay を再起動します。
- **移動**　自動起動をオフにして「設定を保存」を押し、終了します。SteamVR ドライバーを登録している場合は先に `vrpathreg.exe removedriver "<旧展開先>\driver\ftbatterylink"` で解除し、フォルダーごと移動した後、必要に応じて新しい場所で再登録・自動起動の有効化を行います。
- **削除**　自動起動をオフにして保存し、終了します。SteamVR ドライバーを登録している場合は `vrpathreg.exe removedriver "<展開先>\driver\ftbatterylink"` で解除してから展開先を削除します。共有データも不要なら、`%APPDATA%\FTBatteryLink` 内の `settings.json`・`state.json` と `%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json` を削除します。

### 初回起動・初期設定

両版で設定を共有します。自動起動に登録できるのはどちらか一方です。トレイ格納中にショートカット等から再度起動すると、既存のウィンドウが前面に復元されます。

通常は Baballonia の設定ファイルから接続先を自動検出します。機器が見つからないときは「設定」→「手動ホスト」に機器の LAN 内 IP アドレスかホスト名を入力し、「設定を保存」を押します。空欄で保存すると自動検出に戻ります。

<details>
<summary>SHA-256 の照合（任意）</summary>

ダウンロード先で PowerShell を開き、次のコマンドの Hash 欄と GitHub Releases の「Assets」で同じファイル名の横からコピーした SHA-256 値を比較します。ポータブル版ではファイル名を `FT-Battery-Link-Portable.zip` に変更します。一致しない場合は実行しないでください。

```powershell
Get-FileHash .\FT-Battery-Link-Setup.exe -Algorithm SHA256
```

</details>

[変更履歴](CHANGELOG.md) ｜ [プライバシー](docs/privacy.md) ｜ [規約・API 調査](docs/investigation.md) ｜ [第三者ライセンス](docs/third_party_licenses.md) ｜ [MIT ライセンス](LICENSE)
