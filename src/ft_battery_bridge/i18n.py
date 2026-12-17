"""日英文字列。公開文書・GUI用（個人のIP・パスを含めない）。"""
from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "ja": {
        "app_title": "FT Battery Bridge（仮称）",
        "battery": "ナレトラ 残量",
        "state_ok": "接続OK",
        "state_failed": "接続失敗",
        "state_expired": "データ失効",
        "state_unset": "接続先未設定",
        "xsoverlay_running": "XSOverlay 稼働中",
        "xsoverlay_stopped": "XSOverlay 停止中（通知休止）",
        "wrist_on": "手首表示: 有効",
        "wrist_hold": "手首表示: 保留（公式APIに該当機能なし）",
        "wrist_off": "手首表示: 無効",
        "last_update": "最終更新",
        "mdns_name": "設定名(MDNS)",
        "mdns_name_empty": "(空)",
        "mdns_name_missing": "(マーカー未検出)",
        "mdns_resolve_ok": "名前解決: {ip}",
        "mdns_resolve_failed": "名前解決: 失敗（消失は断定しません）",
        "mdns_resolve_none": "名前解決: 設定名なし",
        "ip_match": "IP一致: 一致",
        "ip_mismatch": "IP一致: 不一致",
        "ip_unknown": "IP一致: 比較不能",
        "verified_ip": "検証済みIP（ローカルのみ）",
        "button_open_settings": "本体設定画面を開く",
        "settings_no_verified": "検証済みIPがありません",
        "notify_settings_name_changed": (
            "FW更新後、設定名が空または変更されました。Baballonia の Face Camera 設定"
            "（LastOpenedFaceCamera）を再度開いて確認してください。本体設定画面ボタンから"
            "機器ページを確認できます。"
        ),
        "fw_current": "FW 現在版",
        "fw_latest": "FW 確認済み最新版",
        "fw_verified_at": "確認日時",
        "fw_cannot_verify": "確認できません",
        "fw_none_registered": "出典確認済み情報なし",
        "button_conn_test": "接続テスト",
        "button_notify_test": "通知テスト",
        "button_fw_check": "FW 手動確認",
        "thresholds": "閾値（%）",
        "auto_start": "自動起動（任意）",
        "fw_auto_check": "FW 定期確認（任意・既定OFF）",
        "settings_saved": "設定を保存しました",
        "notify_battery_low": "ナレトラ 残量 {level}% 以下",
        "notify_fw_new": "NareFace FW 新版 {version} が確認されました（公式Discord参照）",
        "diag_header": "診断（秘密情報を含みません）",
    },
    "en": {
        "app_title": "FT Battery Bridge (working title)",
        "battery": "NareTra battery",
        "state_ok": "Connected",
        "state_failed": "Connection failed",
        "state_expired": "Data expired",
        "state_unset": "No target configured",
        "xsoverlay_running": "XSOverlay running",
        "xsoverlay_stopped": "XSOverlay stopped (notifications paused)",
        "wrist_on": "Wrist display: enabled",
        "wrist_hold": "Wrist display: held (no official API available)",
        "wrist_off": "Wrist display: disabled",
        "last_update": "Last update",
        "mdns_name": "Settings name (MDNS)",
        "mdns_name_empty": "(empty)",
        "mdns_name_missing": "(marker not found)",
        "mdns_resolve_ok": "Name resolution: {ip}",
        "mdns_resolve_failed": "Name resolution: failed (absence not concluded)",
        "mdns_resolve_none": "Name resolution: no settings name",
        "ip_match": "IP match: matched",
        "ip_mismatch": "IP match: mismatched",
        "ip_unknown": "IP match: cannot compare",
        "verified_ip": "Verified IP (local only)",
        "button_open_settings": "Open device settings page",
        "settings_no_verified": "No verified IP available",
        "notify_settings_name_changed": (
            "After a firmware update the settings name is empty or changed. Re-open the "
            "Baballonia Face Camera settings (LastOpenedFaceCamera) to verify. Use the "
            "device settings button to check the device page."
        ),
        "fw_current": "FW current version",
        "fw_latest": "FW verified latest",
        "fw_verified_at": "Verified at",
        "fw_cannot_verify": "Cannot verify",
        "fw_none_registered": "No verified source registered",
        "button_conn_test": "Connection test",
        "button_notify_test": "Notification test",
        "button_fw_check": "Check FW now",
        "thresholds": "Thresholds (%)",
        "auto_start": "Auto-start (optional)",
        "fw_auto_check": "Periodic FW check (optional, default OFF)",
        "settings_saved": "Settings saved",
        "notify_battery_low": "NareTra battery at or below {level}%",
        "notify_fw_new": "New NareFace FW {version} verified (see official Discord)",
        "diag_header": "Diagnostics (no secret data)",
    },
}


def t(lang: str, key: str, **fmt) -> str:
    table = STRINGS.get(lang, STRINGS["ja"])
    text = table.get(key, STRINGS["ja"].get(key, key))
    return text.format(**fmt) if fmt else text
