"""Mac 一条龙按整轮汇总 QQ，仅使用当前实例已有的通知设置。"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from one_dragon.base.push.push_service import QQ_ROUND
from one_dragon.utils import os_utils
from one_dragon.utils.log_utils import log
from zzz_od.application.charge_plan.power_summary import PowerSummary

if TYPE_CHECKING:
    from contextvars import Token
    from types import TracebackType

    from zzz_od.context.zzz_context import ZContext


NAMES = {
    'email': '邮件',
    'daily_signin': '签到',
    'random_play': '录像店',
    'coffee': '咖啡',
    'charge_plan': '体力刷本',
    'city_fund': '丽都城募',
    'ridu_weekly': '丽都周纪',
    'engagement_reward': '活跃度奖励',
}


class DailyReport:
    """完整运行结束时由最外层汇报，单独运行应用时沿用原通知。"""

    def __init__(self, label: str, *, ctx: ZContext) -> None:
        self.ctx = ctx
        self.label = label
        self.results: dict[str, bool | None] = {}
        self.complete = False
        self.token: Token | None = None
        self.power_summary: PowerSummary | None = None

    def __enter__(self) -> DailyReport:
        parent = QQ_ROUND.get()
        if parent is not None:
            self.results = parent
        elif self.ctx.notify_config.qq_merge_round:
            self.power_summary = PowerSummary(Path(os_utils.get_work_dir()), 1)
            self.token = QQ_ROUND.set(self.results)
        return self

    def render(self) -> tuple[str, str]:
        ok = self.complete and all(v is True for v in self.results.values())
        title = f'绝区零 · {self.label} · ' + ('已完成' if ok else '未完成')
        lines = []
        for state, label in [(True, '完成'), (False, '失败'), (None, '未核实')]:
            names = [NAMES.get(k, '其他任务') for k, v in self.results.items() if v is state]
            if names:
                lines.append(label + '　' + '、'.join(names))
        if 'charge_plan' in self.results and self.power_summary is not None:
            lines.append(self.power_summary.render())
        if not ok:
            lines.append('本轮未完成，请检查运行记录')
        elif not lines:
            lines.append('本轮没有待执行项目')
        return title, '\n'.join(lines)

    def __exit__(
        self, exc_type: type[BaseException] | None,
        exc_value: BaseException | None, tb: TracebackType | None,
    ) -> None:
        if self.token is None:
            return
        QQ_ROUND.reset(self.token)
        self.token = None
        if exc_type is not None:
            self.complete = False
        try:
            if self.ctx.notify_config.enable_notify:
                self.ctx.push_service.push_async(*self.render(), channel_id='QQ_BOT')
        except Exception as exc:
            log.warning('QQ 汇总未确认送达，不重复推送 %s', type(exc).__name__)
