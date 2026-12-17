"""FT Battery Bridge（仮称。正式名称は保留）。

NareFace 機器のルートページ先頭のみから電池残量（window.__SOC）と
ファームウェア版（window.__VER）を読み、XSOverlay の公式 WebSocket API
経由で通知・表示連携する非公式アプリ。

- 映像・設定全文・認証情報は取得/保存しない
- 利用統計なし
- LAN 内の指定機器の / だけを読む（リダイレクト追跡なし）
"""

__version__ = "0.1.0"
