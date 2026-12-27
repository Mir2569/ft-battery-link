# FT Battery Link 開発ガイド

最初にルートの [AGENTS.md](../../AGENTS.md) を全文確認する。以下はリポジトリのルートから作業する場合の案内。

| 依頼の例 | 選ぶ Skill | 最初に読む資料 |
|---|---|---|
| 作業を引き継ぐ、設計の影響を調べる | `ftbl-development` | [開発と引き継ぎ](development.md)・[設計判断](decisions.md) |
| 文書を同期する、リリース準備を行う | `ftbl-development`・`ftbl-build` | [文書同期とリリース準備](development.md#文書同期とリリース準備)・[配布物](testing.md#配布物) |
| 機器を検出できない、FWだけ空になる | `ftbl-device` | [取得と識別](architecture.md#取得と識別) |
| 高倍率で保存できない、翻訳が残る | `ftbl-gui` | [画面と翻訳](testing.md#画面と翻訳) |
| 手首に表示されない、通知が重複する | `ftbl-steamvr` | [手首表示と通知](architecture.md#手首表示と通知) |
| 再現テストを追加する、失敗やスキップを調べる | `ftbl-testing` | [隔離と回帰検証](testing.md) |
| ZIPやインストーラーの内容を調べる | `ftbl-build` | [配布物](testing.md#配布物) |
| PRをレビューする、指摘を再検証する | `ftbl-review` | [レビュー](review.md) |
| Issue起票、PR作成、レビュー返信を扱う | `ftbl-github` | [GitHubでの作業](development.md#githubでの作業) |

Codex は `.agents/skills/`、Claude Code は `.claude/skills/` に入口を置く。
選択条件や参照先を変更するときは両方の同名フォルダーの `SKILL.md` を揃える。
実装に依存する手順はこの資料に集約し、仕様変更の際に該当箇所を更新する。
