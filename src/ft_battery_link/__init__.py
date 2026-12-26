"""FT Battery Link。

NareFace 機器のルートページ先頭のみから電池残量（window.__SOC）と
ファームウェア版（window.__VER）を読み、XSOverlay の公式 WebSocket API
（通知）と同梱 SteamVR（OpenVR）仮想バッテリードライバー（手首の電池一覧）
で連携する非公式アプリ。

- 映像・設定全文・認証情報は取得/保存しない
- 利用統計なし
- LAN 内の指定機器の / だけを読む（リダイレクト追跡なし）
"""

__version__ = "0.1.0"
