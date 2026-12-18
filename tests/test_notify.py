import pytest

from ft_battery_link.notify import SettingsNameNotifier, ThresholdNotifier


def test_each_stage_once_and_reenable():
    n = ThresholdNotifier(thresholds=(20, 10, 5), reenable_at=25)
    assert n.on_sample(99) is None
    assert n.on_sample(21) is None
    assert n.on_sample(20) == 20      # 20%段階で1回
    n.confirm()
    assert n.on_sample(19) is None    # 20段階はfired済み
    assert n.on_sample(10) == 10      # 10%段階で1回
    n.confirm()
    assert n.on_sample(9) is None
    assert n.on_sample(5) == 5        # 5%段階で1回
    n.confirm()
    assert n.on_sample(4) is None
    assert n.on_sample(25) is None    # 25%以上で再有効化
    assert n.on_sample(20) == 20      # 再有効化後、再度20%で発火
    n.confirm()


def test_multi_stage_drop_notifies_once():
    n = ThresholdNotifier(thresholds=(20, 10, 5), reenable_at=25)
    assert n.on_sample(99) is None
    assert n.on_sample(4) == 5        # 複数段階を下回ったら最低段階1件だけ
    assert n.on_sample(15) is None    # 到達済み段階はfired扱いで再発火しない
    assert n.on_sample(10) is None


def test_pause_resume():
    n = ThresholdNotifier(thresholds=(20, 10, 5), reenable_at=25)
    n.pause()
    assert n.on_sample(10) is None    # 停止中は休止
    n.resume()
    assert n.on_sample(10) == 10      # 復帰後のサンプルで再開


def test_reset():
    n = ThresholdNotifier(thresholds=(20, 10, 5), reenable_at=25)
    assert n.on_sample(15) == 20  # 15%は20%段階を下回っている
    n.reset()
    assert n.on_sample(15) == 20


def test_invalid_thresholds():
    with pytest.raises(ValueError):
        ThresholdNotifier(thresholds=(101,))
    with pytest.raises(ValueError):
        ThresholdNotifier(reenable_at=0)
    with pytest.raises(ValueError):
        ThresholdNotifier(thresholds=(True,))  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ThresholdNotifier(reenable_at=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ThresholdNotifier(thresholds=(20, 10), reenable_at=20)


def test_notifier_paused_reenable_soc_zero_none_and_settings_negative_cases():
    n = ThresholdNotifier(thresholds=(20, 10, 0), reenable_at=25)
    assert n.on_sample(None) is None
    assert n.on_sample(0) == 0
    n.confirm()
    n.pause()
    assert n.on_sample(25) is None  # 休止中でも >= reenable_at で再有効化される
    n.resume()
    assert n.on_sample(20) == 20

    sn = SettingsNameNotifier()
    assert sn.on_sample("1.0.4c", "nareface") is False
    # FW 変更でも設定名が同じ非空名なら通知しない
    assert sn.on_sample("1.0.5", "nareface") is False
    # 同一 FW で設定名変更も通知しない
    assert sn.on_sample("1.0.5", "renamed") is False
    # cancel_alert 後に別キーを受けたら古いリトライキーは消える
    assert sn.on_sample("1.0.6", "") is True
    sn.cancel_alert()
    assert sn.on_sample("1.0.6", "restored") is False
    assert sn.on_sample("1.0.7", "restored") is False


def test_settings_name_notifier_ignores_empty_name_when_version_none():
    sn = SettingsNameNotifier()
    assert sn.on_sample("1.0.4c", "nareface") is False
    assert sn.on_sample(None, "") is False
    # 空名混入を挟んでも設定名が同じなら誤通知しない
    assert sn.on_sample("1.0.5", "nareface") is False
