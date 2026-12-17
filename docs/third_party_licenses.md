# 第三者ライセンス

本アプリの同梱・再配布物とそれぞれのライセンス。アプリ本体コードは MIT（LICENSE）。

## 実行時依存

| package | license | 用途 |
|---|---|---|
| websockets | BSD-3-Clause | XSOverlay 公式 WebSocket クライアント |
| pystray | LGPLv3 | トレイ常駐（EXEに同梱。上流ソースは公開されており、ユーザーはライブラリを置換・再構築できる） |
| Pillow | MIT-CMU | トレイアイコン描画 |

ライセンス表記はインストール済みパッケージのメタデータ（`importlib.metadata`、2026-12-17 確認）に基づく:
websockets BSD-3-Clause / pystray LGPLv3 / Pillow MIT-CMU / pyinstaller "GPLv2-or-later with a special exception"。

## 標準ライブラリ（Python Software Foundation）

tkinter、http.client、socket、ipaddress、hashlib、json、threading、winreg — PSFライセンス。Python本体は同梱せずPyInstallerで打包する。

## ビルドツール

- PyInstaller: GPL-2.0-with-GPL-exception。例外条項により、PyInstallerで作成したアプリ本体はGPLに強制されず配布可能（原文は docs/investigation.md に引用。確認日 2026-12-17）
- pyinstaller-hooks-contrib / altgraph / pefile / pywin32-ctypes: ビルド時のみ。各パッケージ同梱ライセンスに従う
- pytest / Pygments / pluggy 等: 開発時のみ

## 参照する外部アプリ（同梱しない）

- Baballonia: "Babble Software Distribution License 1.0"（Copyright 2025 PARADIGM REALITY ENHANCEMENT LABS LLC、SPDX NOASSERTION、非商業制限あり）。本アプリはコード・ファイル転用せず、ユーザー自身のPC上の設定ファイル `LocalSettings.json` の読み取りのみ（根拠: docs/investigation.md §3）。
- XSOverlay: Steam購入アプリ。改変・パッチは Steam Subscriber Agreement により Valve の書面同意が必要（根拠: docs/investigation.md §2）。本アプリは公式WebSocket APIのみ使用し、改変しない。
- NareFace / NareMotion: 機器・公式サイト。出典URLのみ引用し、資産転用なし。

## 商標・第三者資産

NareMotion・Baballonia・NareFace・XSOverlay のロゴやファイルは無許諾転用しない。本リポジトリは自作コードとテキストのみを含む。
