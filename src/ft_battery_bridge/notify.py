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

    def on_sample(self, soc: int) -> int | None:
        """このサンプルで通知すべき段階を返す（通知なしは None）。"""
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
