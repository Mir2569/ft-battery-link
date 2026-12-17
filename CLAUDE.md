# CLAUDE.md

このリポジトリの Claude Code 用規約。AGENTS.md と同じ制約・技術規約を適用する。

- 作業はこのリポジトリ内のみ。リポジトリ外の読み取りも変更もしない。
- コミット前に `git status` で秘密・個人情報・ローカル指示書（*.local.md）・venv・dist・バックアップの混入を確認する。
- テストは隔離合成データ。実機（NareFace/Baballonia/XSOverlay）への実行・適用は行わない。
- ファームウェア書き込み・ `/ota` アクセス・Discord自動収集・パッチ適用は禁止。
- 版比較と残量検証は src/ft_battery_bridge/version.py と soc.py が単一の真実装。
