# 設計判断と変更予定

[共通規約](../../AGENTS.md) と対象ブランチの実装を確認する。PR番号は判断の背景を調べる手掛かり。古いPRの完了条件を現在の要件として転記しない。

## 現在の判断

- **導入**　正式名称は FT Battery Link（PR #43）。公開版（v1.0.0 以降）の利用環境を前提とし、公開前の旧名称や開発中の廃止機能に関する移行案内・注記は追加しない。明示依頼のない旧環境向け互換機能や移行処理は新設しない。
- **機器名**　利用案内では [v1.0.0 の公開本文](https://github.com/Mir2569/ft-battery-link/releases/tag/v1.0.0) に合わせて「NARE FACIAL TRACKER（ナレトラ）」、英語では「NARE FACIAL TRACKER (NareTra)」と書く。公式マニュアルのリンク名、実装上の識別子、ホスト名の例はそのまま使う。
- **配布**　[PR #99](https://github.com/Mir2569/ft-battery-link/pull/99) 以降はセットアップとポータブル ZIP を添付し、各ファイルの SHA-256 は Assets で確認する。[検証手順](testing.md#リリース時の照合)を参照。
- **機器の識別**　ページ先頭の固定URLだけに依存すると正しい機器も拒否する（PR #20）。[識別条件](architecture.md#取得と識別)を検証し、読み取り量を増やさない。
- **FW**　機器から取得した現在版だけを表示する。最新版判定・確認日時・手動／定期確認・新版通知は廃止済み（PR #69）。情報源の確認は利用者が公式Discordまたは更新ガイドを開いて行う。設定名の復旧案内は残す。
- **手首と通知**　[XSOverlay の手首画面](https://xsoverlay.vercel.app/getting-started/wrist-overlay)は SteamVR の電池情報を表示する。ドライバー登録には [SteamVR 付属の vrpathreg.exe](https://github.com/ValveSoftware/openvr/blob/master/docs/Driver_API_Documentation.md#building--development-environment) を使う。通知には XSOverlay の公式 API を使う（PR #71・#75）。同梱ドライバーの登録が必要なのは手首表示のみ。ドライバー登録、状態の受け渡し、HMDでの表示は別々に検証する。XSOverlay を改変しない。
- **外部共有**　[Issue #72](https://github.com/Mir2569/ft-battery-link/issues/72) でローカルHTTPを廃止。手首表示、低残量通知と通知アイコン、機器取得が独立して動くことを確認する。

## 変更予定を調べるとき

着手時に関連Issueの本文・状態、対応PRのマージ先、対象コードを照合する。下表は調査の入口で、完了状況はGitHubで確認する。

| Issue | 判断に使う観点 |
|---|---|
| #62・#63 | GUIの責務分割とスレッド間の共有状態。現在の処理の実行元とロック範囲を追ってから変更する。 |
| #64・#65 | 共通処理と状態の型。既存の正規化や状態定義を探し、同じ判定を別の層に増やさない。 |
| #66・#67 | テストの決定性とビルド構成。提案中のスクリプトや設定の存在を前提にせず、CIが実行するコマンドを確認する。 |
