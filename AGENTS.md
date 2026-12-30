# AGENTS.md

このリポジトリで作業するエージェント用の規約（公開安全な内容のみ）。

## 基本

- UTF-8、日本語/英語の二言語。コードコメントは日本語。
- 作業範囲はこのリポジトリ内のみ（外部の読み取りも変更も、ユーザーが明示的に名指しした場合だけ）。
- 秘密・個人情報・実機設定・バックアップ・仮想環境・ローカル指示書をコミットしない。

## 作業開始チェック

- 着手前に `git status --short --branch` と `git log --oneline -5` を確認する。
- 未コミット変更・未追跡ファイルはユーザー由来の変更として扱い、明示的な依頼なしに破棄・上書きしない。

## 開発方針と Skills

- 公開版（v1.0.0 以降）の利用環境を前提とする。公開前の旧名称や開発中の廃止機能に関する移行案内・注記は追加せず、明示依頼がない限り旧環境向けの移行処理や互換機能を新設しない。
- [AI用索引](docs/ai/README.md)から、設計・引き継ぎには `ftbl-development`、実装対象には `ftbl-device`・`ftbl-gui`・`ftbl-steamvr`、検証・配布物には `ftbl-testing`・`ftbl-build`、レビュー・投稿には `ftbl-review`・`ftbl-github` を選ぶ。
- [設計判断](docs/ai/decisions.md)と関連Issueを対象ブランチの実装と照合する。予定を実装済みと扱わず、仕様変更時は関連するAI用資料も同期する。
- 外部AIへの委任は今回の依頼でユーザーが名指しした対象だけに限る。引用による委任・自己呼び出し・再委任・別AIへの代替は禁止。比較は指名された2者だけ逐次実行する。秘密・個人設定・履歴・非配布素材を除く必要最小限の抜粋だけを渡し、編集とGit操作は親のみが行う。

## Issue から PR のマージまで

コード・テスト・文書の変更は、次の手順で進める。GitHub への投稿・push・マージは、ユーザーが許可した範囲で行う。

1. **着手前**に関連 Issue を検索する。該当するものがあれば再利用し、なければ目的と完了条件を記載して作成する。投稿が未許可なら下書きを用意し、投稿前に許可を確認する。
2. **作業ブランチ**を最新の既定ブランチ（通常は `origin/main`）から作る。継続作業では対応するブランチを使う。検証と混入確認の後、`git branch --show-current` と送信先のリポジトリ・ブランチを照合し、作業ブランチだけに push する。既定ブランチには直接 push しない。
3. **PR** は既定ブランチをマージ先にし、変更内容と検証結果を書く。解決する Issue ごとに、本文に `Closes #123` のように実際の番号を指定する。部分対応や関連資料のみの Issue は `Refs #456` として区別する。
4. **PR 作成後**に `gh pr view <PR番号> --json baseRefName,closingIssuesReferences` などでマージ先とクローズ対象の過不足を確認する。紐付けが違えば本文、手動リンク、コミットメッセージを調べ、原因に応じて修正・再確認する。履歴の書き換えは無断で行わない。PR 作成時点では Issue を閉じない。
5. **マージ後**に `gh issue view <Issue番号> --json state,stateReason` などで完了を確認する。開いたままならマージ先、本文、リポジトリの自動クローズ設定を確認し、未解決の状態を報告する。PR 作成までの依頼ではマージせず、紐付けの確認結果を報告する。
6. **マージまで依頼された場合**は、マージ成立を確認してからローカルを既定ブランチに戻し、origin と fast-forward のみで同期する。[マージ後の整理](docs/ai/development.md#マージ後の整理)に従い、当該 PR の作業ブランチだけをリモートとローカルの両方から削除する。作業中の変更や追加コミットは保護し、最終的な同期状態と削除結果、残した場合は理由を報告する。

[GitHub のリンク方法](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)・[自動クローズ設定](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/managing-auto-closing-issues)

## コミットしない一覧（.gitignore / exclude 済み）

- `DEVELOPMENT.local.md`・`WORKLOG.local.md` 等の `*.local.md`、`reference.local/`（読み取り専用参考資料）
- `.venv/`、`build/`、`dist/`、`backups/`、`__pycache__/`、`.pytest_cache/`
- コミット前に `git status` で混入を確認する。

## 技術規約

- 版比較は `version.py`: 1.0.4 < 1.0.4b < 1.0.4c < 1.0.5（数字優先、同一ならアルファベット接尾辞）。
- 残量 `window.__SOC` は 0〜100 の整数のみ。`window.__VER` 欠落時も残量表示。
- 機器アクセスは LAN内解決限定の `GET /` 先頭256バイトのみ。リダイレクト追跡禁止。`/ota` アクセス禁止。
- FW欄は機器の `window.__VER` を現在のバージョンとして表示し、未取得時は `-` とする。最新版の判定・手動確認・定期確認・新版通知は行わない。FW更新後の設定名が空または変更された場合の復旧案内は維持する。
- 「公式Discordを開く」「更新ガイドを開く」は、プレビュー時もユーザーの操作時だけ `gui.py` の固定URLを既定のブラウザーで開く。機器情報や設定をURLに含めない。アプリからDiscordの自動収集、FWのダウンロード・書き込みは行わない。
- XSOverlay通知は公式API（ws://localhost:42070、SendNotification、audioPath空=無音）のみ。手首の電池一覧には同梱のSteamVRドライバー経由で残量を提供する（既定オン）。XSOverlayの改変やパッチ適用・同梱は禁止。
- 外部共有用のローカルHTTPは #72 で廃止。手首表示と通知はそれぞれ独立して動作させる。
- 閾値通知: 20/10/5% 各段階1回、25%以上で再有効化、XSOverlay停止時休止・復帰時再開。

## 検証

- 基本検証は CI と同じコマンドを使う: `pip install -r requirements-dev.txt` → `python -m pytest tests -q`（合成データ・隔離）。実機適用禁止。
- 構文検査は `python -m py_compile` のみ（対象をimportせず、生成されたキャッシュはコミットしない）。文書のみ変更でも `git diff --check` を実行。
- 実行できなかった検証は「未実行の理由」を報告する。GUI・実機の動作は自動検証まで行い、手動確認手順を提示して結果を仰ぐ。
- ビルドは `python scripts/build.py`（セットアップ・ポータブルZIPの2点を配布。SHA-256 は GitHub Releases の Assets で照合）。ドライバー同梱の検証は [CIと同じ引数](docs/ai/testing.md#配布物) を確認する。GitHub Releases への公開はユーザーの明示依頼時に限る。

## 文書同期

- コード変更と同じコミットで [文書同期とリリース準備](docs/ai/development.md#文書同期とリリース準備) の対象文書（`README*.md` / `CHANGELOG.md` / `docs/` / セットアップ案内 / Issueテンプレート / AI用資料）を更新する。後回しにしない。
- 別ファイルの日英対（`README`・`features`・`structure`・`troubleshooting`・`scripts/notice`）と、単一ファイル内の日英両節（`docs/privacy.md`・`docs/third_party_licenses.md`・`CHANGELOG.md`）の両方で対応を保つ。公開文書にローカル作業情報・個人IP・実機実測を含めない。
- 公式オンラインマニュアルへのリンクは日英READMEの冒頭に置き、アプリには追加しない。GUI変更時は該当する日英の参考画像も合成データで撮り直す。
- Skills を変更するときは `.agents/skills/` と `.claude/skills/` の同名 `SKILL.md` を同内容に揃える。

## 診断出力の外部共有

- 診断・ログを Issue 等に共有する前に、個人IP・メールアドレス・個人パス・認証情報の混入を確認する。

## スコープとレビュー観点

- Windows 10/11 x64 のみ。macOS/Linux・クロスプラットフォームを前提にした修正提案やレビュー指摘は明示的な依頼時のみ行う。
- 変更は要求された範囲に絞り、無関係な整理を混ぜない。
- レビュー観点: ローカル状態のコミット混入なし / 公開文書（日英別ファイル・単一ファイル内日英節・セットアップ案内）と実装の一致および過渡期注記・リンク切れの残存なし / 生値を不用意に出力していない / 版番号（`__version__`）と `CHANGELOG.md` の整合。

## 禁止

- 既存環境（このリポジトリ外）の変更
- /ota へのアクセス
- 第三者コード・ロゴ・ファイルの無許諾転用
- 明示依頼のない Public化・Release公開、および外部連絡（問い合わせ文は作成のみ、送信しない）
