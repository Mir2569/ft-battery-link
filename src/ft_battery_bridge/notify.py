"""閾値通知の状態機械。

- 20/10/5% の各段階で一度だけ無音通知
- 残量 25% 以上で全段階を再有効化
- XSOverlay 停止中は休止（発火しない・firedも更新しない）、復帰後に再開

1サンプルで複数の段階を下回った場合、最も低い段階のみ1件通知し、
到達した全段階を fired として記録する（重複通知の防止）。
"""
from __future__ import annotations

DEFAULT_THRESHOLDS = (20, 10, 5)
DEFAULT_REENABLE_AT = 25


class ThresholdNotifier:
    def __init__(
        self,
        thresholds: tuple[int, ...] = DEFAULT_THRESHOLDS,
        reenable_at: int = DEFAULT_REENABLE_AT,
    ) -> None:
        if any(t < 0 or t > 100 for t in thresholds):
            raise ValueError("閾値は0〜100の整数")
        if reenable_at < 1 or reenable_at > 100:
            raise ValueError("再有効化値は1〜100の整数")
        self.thresholds = tuple(sorted(thresholds))
        self.reenable_at = reenable_at
        self._fired: set[int] = set()
        self.paused = False

    def pause(self) -> None:
        self.paused = True

    def resume(self) -> None:
        self.paused = False

    def on_sample(self, soc: int | None) -> int | None:
        """このサンプルで通知すべき段階を返す（通知なしは None）。"""
        if soc is None:
            # 不明サンプル（失効・未取得）では発火しない
            return None
        if soc >= self.reenable_at:
            self._fired.clear()
            return None

        if self.paused:
            # 休止中: 通知せず、fired 状態も変化させない（復帰後の再開に備える）
            return None

        reached = [t for t in self.thresholds if soc <= t and t not in self._fired]
        if not reached:
            return None

        level = min(reached)
        # このサンプルで到達した上位段階もまとめて fired にする
        for t in self.thresholds:
            if soc <= t:
                self._fired.add(t)
        return level

    def reset(self) -> None:
        """全段階の fired 記録を消去（再有効化と同じ）。"""
        self._fired.clear()


class SettingsNameNotifier:
    """FW版の変更前後で設定名(MDNS)が空または変更されたら一度だけ通知する。

    - 版が both 既知で異なる → FW変更と判定
    - そのとき設定名が空・マーカー欠落・前回から変更 → 復旧案内を1回通知
    - 同じ (新版, 新名) の組み合わせでは再通知しない
    - 設定名欠落・取得失敗を「消失」と断定しない（案内のみ）
    """

    def __init__(self) -> None:
        self._prev_version: str | None = None
        self._prev_name: str | None = None
        self._notified_key: tuple[str, str | None] | None = None

    def on_sample(self, version: str | None, name: str | None) -> bool:
        """通知すべきなら True（name: マーカー欠落=None、空名=""）。"""
        if version is None:
            # 版不明のサンプルではFW変更判定しない（名前は記録のみ更新）
            if name is not None:
                self._prev_name = name
            return False

        changed = self._prev_version is not None and version != self._prev_version
        notify = False
        if changed:
            name_empty = name is None or name == ""
            name_changed = self._prev_name is not None and name != self._prev_name
            if (name_empty or name_changed) and self._notified_key != (version, name):
                notify = True
                self._notified_key = (version, name)
        if name is None or name == "":
            # 空名・欠落は次回変更判定の「前回名」として保持しない
            self._prev_name = None if name == "" else self._prev_name
        elif name:
            self._prev_name = name
        self._prev_version = version
        return notify

    def reset(self) -> None:
        self._prev_version = None
        self._prev_name = None
        self._notified_key = None
