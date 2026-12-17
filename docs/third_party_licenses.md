# 第三者ライセンス

本アプリの同梱・再配布物とそれぞれのライセンス。アプリ本体コードは MIT（LICENSE）。

## 実行時依存

| package | license | 用途 |
|---|---|---|
| websockets | BSD-3-Clause | XSOverlay 公式 WebSocket クライアント |
| pystray | MIT | トレイ常駐 |
| Pillow | MIT | トレイアイコン描画 |

## 標準ライブラリ（Python Software Foundation）

tkinter、http.client、socket、ipaddress、hashlib、json、threading、winreg — PSFライセンス。Python本体は同梱せずPyInstallerで打包する。

## ビルドツール

- PyInstaller: GPL-2.0-with-GPL-exception。例外条項により、PyInstallerで作成したアプリ本体はGPLに強制されず配布可能（原文は docs/investigation.md に引用。確認日 2026-12-17）
- pyinstaller-hooks-contrib / altgraph / pefile / pywin32-ctypes: ビルド時のみ。各パッケージ同梱ライセンスに従う
- pytest / Pygments / pluggy 等: 開発時のみ

## 商標・第三者資産

NareMotion・Baballonia・NareFace・XSOverlay のロゴやファイルは無許諾転用しない。本リポジトリは自作コードとテキストのみを含む。
