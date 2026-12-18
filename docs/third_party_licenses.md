# 第三者ライセンス

本アプリの同梱・再配布物とそれぞれのライセンス。アプリ本体コードは MIT（LICENSE）。

## 実行時依存

| package | license | 用途 |
|---|---|---|
| websockets | BSD-3-Clause | XSOverlay 公式 WebSocket クライアント |
| pystray | LGPLv3 | トレイ常駐（ZIP 内の lib/pystray に未変更のソースを同梱） |
| Pillow | MIT-CMU | アプリアイコン・トレイアイコン描画 |

ライセンス表記はインストール済みパッケージのメタデータ（`importlib.metadata`、2026-12-17 確認）に基づく:
websockets BSD-3-Clause / pystray LGPLv3 / Pillow MIT-CMU / pyinstaller "GPLv2-or-later with a special exception"。

## ZIP とライブラリの交換 / ZIP and library replacement

ZIP の LICENSE はアプリ本体用。licenses/ に上記3パッケージ、six、PyInstaller の配布元の条文を収録する。pystray の GPLv3・LGPLv3 は licenses/pystray/ の COPYING・COPYING.LGPL を参照。アプリを終了し、lib/pystray を互換性のある変更版に交換して再起動できる。変更とそのデバッグのためのリバースエンジニアリングを妨げない。

The ZIP includes the application LICENSE and upstream texts in licenses/. See licenses/pystray/COPYING and COPYING.LGPL for GPLv3 and LGPLv3. Exit the app, replace lib/pystray with a compatible modified copy and restart. Modification and reverse engineering for debugging such changes are permitted.

## 標準ライブラリ（Python Software Foundation）

tkinter、http.client、socket、ipaddress、hashlib、json、threading、winreg — PSFライセンス。PyInstaller で Python ランタイムを EXE に組み込む。

## ビルドツール

- PyInstaller: GPL-2.0-with-GPL-exception。例外条項により、PyInstallerで作成したアプリ本体はGPLに強制されず配布可能（原文は docs/investigation.md に引用。確認日 2026-12-17）
- pyinstaller-hooks-contrib / altgraph / pefile / pywin32-ctypes: ビルド時のみ。各パッケージ同梱ライセンスに従う
- pytest / Pygments / pluggy 等: 開発時のみ

## 参照する外部アプリ（同梱しない）

- Baballonia: "Babble Software Distribution License 1.0"（Copyright 2025 PARADIGM REALITY ENHANCEMENT LABS LLC、SPDX NOASSERTION、非商業制限あり）。本アプリはコード・ファイル転用せず、ユーザー自身のPC上の設定ファイル `LocalSettings.json` の読み取りのみ（根拠: docs/investigation.md §3）。
- XSOverlay: Steam購入アプリ。改変・パッチは Steam Subscriber Agreement により Valve の書面同意が必要（根拠: docs/investigation.md §2）。本アプリは公式WebSocket APIのみ使用し、改変しない。
- NareFace / NareMotion: 機器・公式サイト。出典URLのみ引用し、資産転用なし。

## 商標・第三者資産

NareMotion・Baballonia・NareFace・XSOverlay のロゴやファイルは無許諾転用しない。本リポジトリは自作コード・自作アイコン・テキストのみを含む。
