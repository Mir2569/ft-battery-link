import json

from ft_battery_bridge.xsoverlay import build_notification_message


def test_envelope_matches_official_docs():
    msg = build_notification_message("FTBatteryBridge", "残量20%以下", timeout=5)
    assert msg["sender"] == "FTBatteryBridge"
    assert msg["target"] == "xsoverlay"
    assert msg["command"] == "SendNotification"
    # 資料: jsonData は JSON 文字列（ネストオブジェクトではない）
    assert isinstance(msg["jsonData"], str)
    payload = json.loads(msg["jsonData"])
    assert payload["title"] == "残量20%以下"
    assert payload["timeout"] == 5


def test_silent_notification():
    msg = build_notification_message("app", "t")
    payload = json.loads(msg["jsonData"])
    # 資料: audioPath 空 = 無音
    assert payload["audioPath"] == ""
    msg2 = build_notification_message("app", "t", silent=False)
    assert json.loads(msg2["jsonData"])["audioPath"] == "default"
