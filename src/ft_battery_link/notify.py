"""通知の状態機械（閾値・FW更新後の設定名）。

- 20/10/5% の各段階で一度だけ無音通知
- 残量 25% 以上で全段階を再有効化
- XSOverlay 停止中は休止（発火しない・firedも更新しない）、復帰後に再開
- 通知は send_notification() 成功時にのみ confirm() で fired 確定する。
  送信失敗（切断重なり）は rollback() で未送信扱いとし、次回サンプルで再提示する。

1サンプルで複数の段階を下回った場合、最も低い段階のみ1件通知し、
到達した全段階を pending として記録する（重複通知の防止）。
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
        # bool は int のサブクラスだが閾値として拒否する
        if any(isinstance(t, bool) or not isinstance(t, int) or t < 0 or t >= 100 for t in thresholds):
            raise ValueError("閾値は0〜99の整数")
        if isinstance(reenable_at, bool) or not isinstance(reenable_at, int) or not 1 <= reenable_at <= 100:
            raise ValueError("再有効化値は1〜100の整数")
        if thresholds and max(thresholds) >= reenable_at:
            raise ValueError("再有効化値は閾値より大きい値が必要です")
        self.thresholds = tuple(sorted(set(thresholds)))
        self.reenable_at = reenable_at
        self._fired: set[int] = set()
        self._pending: set[int] = set()
        self.paused = False

    def pause(self) -> None:
        self.paused = True

    def resume(self) -> None:
        self.paused = False

    def on_sample(self, soc: int | None) -> int | None:
        """このサンプルで通知すべき段階を返す（通知なしは None）。

        段階は pending（未確定）として記録する。fired 確定は confirm() で行う。
        """
        if soc is None:
            # 不明サンプル（失効・未取得）では発火しない
            return None
        if soc >= self.reenable_at:
            self._fired.clear()
            self._pending.clear()
            return None

        if self.paused:
            # 休止中: 通知せず、fired/pending 状態も変化させない（復帰後の再開に備える）
            return None

        reached = [
            t for t in self.thresholds
            if soc <= t and t not in self._fired and t not in self._pending
        ]
        if not reached:
            return None

        level = min(reached)
        # このサンプルで到達した上位段階もまとめて pending にする
        self._pending.update(reached)
        return level

    def confirm(self) -> None:
        """送信成功後に pending を fired として確定する。"""
        self._fired.update(self._pending)
        self._pending.clear()

    def rollback(self) -> None:
        """送信失敗時に pending を破棄し、次回サンプルで再提示できるようにする。"""
        self._pending.clear()

    def reset(self) -> None:
        """全段階の fired・pending 記録を消去（再有効化と同じ）。"""
        self._fired.clear()
        self._pending.clear()


class SettingsNameNotifier:
    """FW版の変更前後で設定名(MDNS)が空または変更されたら一度だけ通知する。

    - 版が両方とも 既知で異なる → FW変更と判定
    - そのとき設定名が空・マーカー欠落・前回から変更 → 復旧案内を1回通知
    - 同じ (新版, 新名) の組み合わせでは再通知しない
    - 通知済み確定は confirm_alert()（送信成功時）で行う。送信失敗は
      cancel_alert() で未送信扱いとし、次回サンプルで再試行する
      （XSOverlay 停止中の取りこぼし防止）
    - 設定名欠落・取得失敗を「消失」と断定しない（案内のみ）
    """

    def __init__(self) -> None:
        self._prev_version: str | None = None
        self._prev_name: str | None = None
        self._notified_key: tuple[str, str | None] | None = None
        self._retry_key: tuple[str, str | None] | None = None
        self._pending_key: tuple[str, str | None] | None = None

    def on_sample(self, version: str | None, name: str | None) -> bool:
        """通知すべきなら True（name: マーカー欠落=None、空名=""）。"""
        if version is None:
            # 版不明のサンプルではFW変更判定しない（空名は保持せず None に正規化）
            if name == "":
                self._prev_name = None
            elif name is not None:
                self._prev_name = name
            return False

        if self._retry_key is not None:
            self._pending_key = self._retry_key
            self._retry_key = None
            if self._pending_key == (version, name):
                return True
            self._pending_key = None
        changed = self._prev_version is not None and version != self._prev_version
        notify = False
        if changed:
            name_empty = name is None or name == ""
            name_changed = self._prev_name is not None and name != self._prev_name
            if (name_empty or name_changed) and self._notified_key != (version, name) and self._pending_key != (version, name):
                notify = True
                self._pending_key = (version, name)
        if name is None or name == "":
            # 空名・欠落は次回変更判定の「前回名」として保持しない
            self._prev_name = None if name == "" else self._prev_name
        elif name:
            self._prev_name = name
        self._prev_version = version
        return notify

    def confirm_alert(self) -> None:
        """送信成功後に pending を通知済みとして確定する。"""
        if self._pending_key is not None:
            self._notified_key = self._pending_key
            self._pending_key = None

    def cancel_alert(self) -> None:
        self._retry_key = self._pending_key
        """送信失敗時に pending を破棄し、次回で再試行できるようにする。"""
        self._pending_key = None

    def reset(self) -> None:
        self._retry_key = None
        self._prev_version = None
        self._prev_name = None
        self._notified_key = None
        self._pending_key = None
