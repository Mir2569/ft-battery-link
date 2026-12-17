# AGENTS.md

このリポジトリで作業するエージェント用の規約（公開安全な内容のみ）。

## 基本

- UTF-8、日本語/英語の二言語。コードコメントは日本語。
- 作業範囲はこのリポジトリ内のみ（外部の読み取りも変更も、ユーザーが明示的に名指しした場合だけ）。
- 秘密・個人情報・実機設定・バックアップ・仮想環境・ローカル指示書をコミットしない。

## 作業開始チェック

- 着手前に `git status --short --branch` と `git log --oneline -5` を確認する。
- 未コミット変更・未追跡ファイルはユーザー由来の変更として扱い、明示的な依頼なしに破棄・上書きしない。

## コミットしない一覧（.gitignore / exclude 済み）

- `DEVELOPMENT.local.md`・`WORKLOG.local.md` 等の `*.local.md`、`reference.local/`（読み取り専用参考資料）
- `.venv/`、`build/`、`dist/`、`backups/`、`__pycache__/`、`.pytest_cache/`
- コミット前に `git status` で混入を確認する。

## 技術規約

- 版比較は `version.py`: 1.0.4 < 1.0.4b < 1.0.4c < 1.0.5（数字優先、同一ならアルファベット接尾辞）。
- 残量 `window.__SOC` は 0〜100 の整数のみ。`window.__VER` 欠落時も残量表示。
- 機器アクセスは LAN内解決限定の `GET /` 先頭256バイトのみ。リダイレクト追跡禁止。`/ota` アクセス禁止。
- FW最新版は出典確認済みレジストリ（device, version, verified_at, source_url）のみ。公式根拠なしの版を最新版として登録しない。失敗・古い・未知形式は「確認できません」。
- XSOverlay通知は公式API（ws://localhost:42070、SendNotification、audioPath空=無音）のみ。手首電池一覧へのカスタム追加は保留（公式API未存在・Steam規約上パッチ不可）。
- 閾値通知: 20/10/5% 各段階1回、25%以上で再有効化、XSOverlay停止時休止・復帰時再開。

## 検証

- 基本検証は CI と同じコマンドを使う: `pip install -r requirements-dev.txt` → `python -m pytest tests -q`（合成データ・隔離）。実機適用禁止。
- 構文検査は `python -m py_compile` のみ（import・キャッシュ生成しない）。文書のみ変更でも `git diff --check` を実行。
- 実行できなかった検証は「未実行の理由」を報告する。GUI・実機の動作は自動検証まで行い、手動確認手順を提示して結果を仰ぐ。
- ビルド: `python scripts/build.py`（EXE・ZIP・SHA256）。GitHub Releases 公開禁止。

## 文書同期

- コード変更と同じコミットで関連文書（README.md / README.en.md / CHANGELOG.md / docs/）を更新する。後回しにしない。
- README の日英対応を保つ。公開文書にローカル作業情報・個人IP・実機実測を含めない。

## 診断出力の外部共有

- 診断・ログを Issue 等に共有する前に、個人IP・メールアドレス・個人パス・認証情報の混入を確認する。

## スコープとレビュー観点

- Windows 10/11 x64 のみ。macOS/Linux・クロスプラットフォームを前提にした修正提案やレビュー指摘は明示的な依頼時のみ行う。
- 変更は要求された範囲に絞り、無関係な整理を混ぜない。
- レビュー観点: ローカル状態のコミット混入なし / README の手順が実際のコマンド・GUI動作と一致 / 生値を不用意に出力していない / 日英READMEの対応。

## 禁止

- 既存環境（このリポジトリ外）の変更
- /ota へのアクセス
- 第三者コード・ロゴ・ファイルの無許諾転用
- Public化・Release公開・外部連絡（問い合わせ文は作成のみ、送信しない）
