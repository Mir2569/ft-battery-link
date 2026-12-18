# FT Battery Link

[English](README.en.md) | 日本語

NareFace（ナレトラ）の電池残量とファームウェア版を表示し、残量が少なくなると XSOverlay で通知します。手首の電池一覧への追加には対応していません。

**Windows 10/11 x64 専用・Python 不要**。個人開発の非公式アプリで、NareMotion / XSOverlay / Valve の承認・支援は受けていません。

[機能と設定](docs/features.md) ｜ [構成・ビルド](docs/structure.md) ｜ [トラブルシューティング](docs/troubleshooting.md) ｜ [NareFace 公式オンラインマニュアル](https://angry-omelet-2c9.notion.site/3d60cdbfcda6801f9644c2cf1063e44e)

## 画面イメージ（参考）

| 状態・詳細（ダーク） | 設定（ライト） |
| --- | --- |
| ![状態・詳細タブ（ダークテーマ）](docs/images/screenshot-ja-dark.png) | ![設定タブ（ライトテーマ）](docs/images/screenshot-ja-light-settings.png) |

> ※合成データによる参考画面です（実機 IP や個人設定は含みません）。

## セットアップ手順

用途に合わせて **インストーラー版（推奨）** または **ポータブル版** のどちらかを選んで導入します。

### インストーラー版（推奨）

1. `FT-Battery-Link-Setup.exe` を開き、言語を選んで案内と MIT ライセンスを確認します。
2. インストール先（既定は `%LocalAppData%\Programs\FT Battery Link`）とオプションを選びます。初回はスタートメニューへの追加がオン、デスクトップへの追加と自動起動がオフです。
3. 選択内容を確認し、「インストール」を押します。完了画面でアプリを起動するか選び（既定はオン）、「完了」を押します。

**更新**　新しいセットアップを実行し、前回と同じ場所を選ぶと設定を引き継げます。

**アンインストール**　Windows の「設定」→「アプリ」で「FT Battery Link」を探し、「アンインストール」を選びます。ポータブル版を引き続き使う場合は、設定と記憶した機器のアドレスを削除するか聞かれたら「いいえ」を選びます。

> セットアップやアンインストールで起動中の案内が出たら、タスクトレイのアイコンから「終了」を選び、案内画面の「OK」で続行します。通常、ウィンドウの「×」ではトレイに格納されます。

### ポータブル版

- **起動**　`FT-Battery-Link-Portable.zip` を専用フォルダーにすべて展開し、同梱フォルダーを残したまま `ft-battery-link.exe` を開きます。
- **更新**　トレイから終了し、同じ場所でフォルダー一式を新しい ZIP の展開内容に入れ替えます。
- **移動**　自動起動をオフにして「設定を保存」を押し、終了します。フォルダーごと移動し、必要なら移動先で自動起動をオンにして保存します。
- **削除**　自動起動をオフにして保存し、終了後に展開先を削除します。共有データも不要なら、`%APPDATA%\FTBatteryLink` 内の `settings.json` と `state.json` を削除します。

### 初回起動・初期設定

両版で設定を共有します。自動起動に登録できるのはどちらか一方です。トレイ格納中にショートカット等から再度起動すると、既存のウィンドウが前面に復元されます。

通常は Baballonia の設定ファイルから接続先を自動検出します。機器が見つからないときは「設定」→「手動ホスト」に機器の LAN 内 IP アドレスかホスト名を入力し、「設定を保存」を押します。空欄で保存すると自動検出に戻ります。

<details>
<summary>SHA256の照合（任意）</summary>

実行前にPowerShellで次のコマンドを実行し、`SHA256SUMS.txt` の同じファイル名の行と比較できます。ポータブル版はファイル名をZIPに置き換えます。不一致の場合は実行しないでください。

```powershell
Get-FileHash .\FT-Battery-Link-Setup.exe -Algorithm SHA256
```

</details>

[プライバシー](docs/privacy.md) ｜ [規約・API 調査](docs/investigation.md) ｜ [第三者ライセンス](docs/third_party_licenses.md) ｜ [MIT ライセンス](LICENSE)
