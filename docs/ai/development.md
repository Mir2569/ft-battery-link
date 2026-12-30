# 開発と引き継ぎ

[共通規約](../../AGENTS.md)の開始チェック後、依頼の完了地点を確認する。調査やレビューだけの依頼では、作業ツリーやGitHubの状態を変えない。過去の会話での投稿・マージ・実機適用の許可を引き継がない。

## 変更範囲を決める

1. [設計判断](decisions.md)から関連Issueを選び、現行ブランチとマージ済みPRの差を調べる。並行作業があれば、対象のコミットと未コミット差分を分けて記録する。
2. [データの流れ](architecture.md)に沿い、入力、保持する状態、出力先を特定する。例えば閾値変更では入力エラー、保存、判定の再有効化、送信結果、ゲージの表示を追う。
3. 変更前の失敗条件を合成データで再現し、[回帰検証](testing.md)を選ぶ。ユーザーに見える変更は日英README・CHANGELOG・関連文書、GUI変更は該当する日英画像も同じコミットに含める。
4. 仕様廃止時には実装、設定、翻訳、テスト、モック、配布物、プライバシー説明、AI用資料を横断確認する。例えば #72 では `git grep -n -E '42137|local_http|/ft([^a-zA-Z_]|$)|/icon\.png'` の結果を精査し、過去の記録と現行の案内を分ける。

## 文書同期とリリース準備

変更時は影響する文書を同じコミットで更新する。別ファイルの日英対だけでなく、1ファイル内に日本語節と英語節を持つ文書（`privacy.md`・`third_party_licenses.md`・`CHANGELOG.md`・Issueテンプレート）の片側更新漏れに注意する。

| 変更内容 | 確認・同期する対象 |
|---|---|
| 導入手順・配布形式・要件 | `README.md`・`README.en.md`、`scripts/notice.ja.txt`・`scripts/notice.en.txt`、`scripts/setup.iss`（`[CustomMessages]` 日英） |
| 画面・操作・文言・エラー案内 | `src/ft_battery_link/i18n.py`、`docs/features.md`・`docs/features.en.md`、`docs/troubleshooting.md`・`docs/troubleshooting.en.md`、合成データの参考画像（`docs/images/` 日英4枚のうち該当画面） |
| 設定キー・保存先・通信・外部起動 | `docs/privacy.md`（日本語節と `# Privacy Policy` 英語節）、`.github/ISSUE_TEMPLATE/bug_report.md`・`feature_request.md` |
| モジュール構成・経路・ビルド引数 | `docs/structure.md`・`docs/structure.en.md`、`docs/ai/architecture.md`（ドライバー変更時は `poc/openvr_driver/README.md` も確認） |
| 依存パッケージ・同梱物・除外設定 | `requirements.txt`・`requirements-dev.txt`、`ft-battery-link.spec`、`scripts/build.py`（ライセンス収集対象）、`docs/third_party_licenses.md`（日本語節と `# Third-Party Licenses` 英語節） |
| 設計判断・開発規約・Skills | `AGENTS.md`、`CLAUDE.md`、`docs/ai/*.md`、`.agents/skills/*/SKILL.md` と `.claude/skills/*/SKILL.md`（両方を同内容に揃える） |
| ユーザーや保守に影響する全変更 | `CHANGELOG.md`（通常開発時は先頭の `## 未リリース / Unreleased` に日英併記で追記） |

### リリース準備（版番号更新）の確認手順

1. `src/ft_battery_link/__init__.py` の `__version__ = "X.Y.Z"` をトップレベル文字列リテラルのまま更新する（`fetch.py` の `USER_AGENT` が参照し、`scripts/build.py` が import せず `ast.parse` で抽出して Inno Setup の `/DAppVersion` に渡すため、動的計算にしない）。
2. `CHANGELOG.md` の `## 未リリース / Unreleased` を `## X.Y.Z (YYYY-MM-DD)` に確定する（リリース後の次回変更時に先頭へ `## 未リリース / Unreleased` を新設する）。
3. 上表の全対象とモジュール docstring を横断確認し、日英片側の更新漏れ、相対リンク・見出しアンカー切れ、廃止済み機能や開発中・未測定・保留の古い注記が残っていないか `git grep` で検査する。`CHANGELOG.md` の過去版記録や `docs/investigation.md`・`docs/issue70_openvr_wrist_investigation.md` の一次資料調査記録は履歴として保持し、現行仕様の案内と区別する。
4. GitHub Releases の公開やリポジトリ公開設定の変更はユーザーの明示依頼範囲でのみ行う。配布物は版更新コミットのマージ後に [配布物手順](testing.md#配布物) に従って検証する。添付対象はセットアップとポータブル ZIP のみ。[リリース時の照合](testing.md#リリース時の照合)に従い、GitHub 標準の SHA-256 を利用する。

### 公開本文と文書の照合

- 対象版の Releases 本文と Assets、同じタグの実装、現在の日英 README を比較する。公開後に変わった配布内容は現在の案内と変更履歴に反映し、タグ時点のビルド手順と区別する。
- 主な機能、導入方法、動作環境、初期設定の順に確認する。PC 表示・VR 内の通知・手首表示を分け、ドライバー登録の要否、初回の既定値、再起動の条件を明記する。設定名は日英の実際の画面表示と照合する。
- 公開本文からリンクした見出しは、リンク先のタグで確認する。文書更新のために公開済みの本文、タグ、配布物を変更しない。変更は明示依頼の対象だけに限る。

## GitHubでの作業

- コミット前に Git の有効な作成者・コミット実行者のメールが意図した GitHub の `noreply` アドレスか確認する。公開前は送信対象の履歴も確認し、個人アドレスをログや投稿に転記しない。GitHub のメール非公開設定や push ブロックだけでは既存履歴は変わらない。
- 履歴変更には明示許可が必要。過去の PR やコミットへの直接リンクに情報が残り得るため、ブランチとタグの検査結果だけで完全な削除を保証しない。

- 対象はフォルダー名から推測せず、`git remote get-url origin` と GitHub の既定ブランチで確認する。Issueは症状と関連モジュールで開閉両方を検索する。新規投稿前にも重複を確認する。
- [Issueからマージまでの規約](../../AGENTS.md)に従い、送信前に `git diff --cached --check`、`git diff --cached --stat` と実差分を確認する。push後にローカルとリモートの作業ブランチのSHAを照合する。
- PR本文には目的、変更点、再現条件、検証結果、未確認点を書く。解決対象だけを `Closes`、関連のみを `Refs` とし、作成後にマージ先と実際のリンクを確認する。最新のheadに対するCIを確認し、未完了・失敗・スキップを区別する。
- レビュー対応では[指摘一覧の照合](review.md#指摘の照合)を行う。返信・解決・マージはそれぞれ依頼範囲を確認する。PR作成までならIssueを開いたまま終了する。

### マージ後の整理

1. マージまで依頼された PR の状態が `MERGED` であることを確認し、マージ先、マージコミット、作業ブランチ名、マージ時の head SHA を記録する。PR 作成だけの場合や未マージで閉じた場合は削除しない。
2. `git status --short --branch` と `git worktree list` を確認する。作業を妨げずに切り替えられる場合は既定ブランチに戻り、`git fetch origin` 後に `git merge --ff-only origin/main`（既定が main の場合）で同期する。HEAD とリモートの先端が一致し、マージコミットを含むことを確認する。同期できなければ変更を破棄せず、整理を止める。
3. 同一リポジトリの当該作業ブランチだけを対象にする。既定・保護・共有ブランチ、別の worktree や開いている PR で使用中のブランチは残す。ローカルとリモートの先端をマージ時の head SHA と照合し、追加コミットや不明点があれば削除しない。
4. リモートはマージ時の SHA を期待値とする `--force-with-lease=refs/heads/<作業ブランチ>:<SHA>` を付けた `git push origin --delete <作業ブランチ>` で、確認後に更新されたブランチを保護する。ローカルは `git branch -d` を使い、squash 等で通常削除できない場合だけ、上記の条件と先端の一致を再確認して当該ブランチを `git branch -D` で削除する。すでに削除済みの側は操作しない。
5. `git ls-remote --heads origin` と `git branch --list` で対象が両方から消えたことを確認し、既定ブランチの SHA と作業ツリーの状態を報告する。

## 引き継ぎ

ブランチと対象SHA、関連IssueとPR、変更済みの範囲、未コミット差分、検証結果と未実施理由、残る判断を簡潔に残す。ローカル作業記録や未加工の診断出力を外部に転載しない。
