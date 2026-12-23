"""Mac 一条龙按整轮汇总 QQ，仅使用当前实例已有的通知设置。"""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from one_dragon.base.push.push_service import QQ_ROUND
from one_dragon.utils import os_utils
from one_dragon.utils.log_utils import log
from zzz_od.application.charge_plan.power_summary import PowerSummary
from zzz_od.application.one_dragon_app.round_album import ALBUM, JOBS, Shot
from zzz_od.application.one_dragon_app.round_details import DETAILS, describe

if TYPE_CHECKING:
    from contextvars import Token
    from types import TracebackType

    from cv2.typing import MatLike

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
        self.complete = self.launched = self.closed = False
        self.reason = ''
        self.elapsed: int = 0
        self.started_at: datetime = datetime.now().astimezone()
        self.started: float = time.monotonic()
        self.album: list[Shot] = []
        self.details: dict[str, str] = {}
        self.album_token: Token | None = None
        self.detail_token: Token | None = None
        self.token: Token | None = None
        self.power_summary: PowerSummary | None = None

    def __enter__(self) -> DailyReport:
        parent = QQ_ROUND.get()
        if parent is not None:
            self.results = parent
        elif self.ctx.notify_config.qq_merge_round:
            self.power_summary = PowerSummary(Path(os_utils.get_work_dir()), 1)
            self.token = QQ_ROUND.set(self.results)
            self.detail_token = DETAILS.set(self.details)
            try:
                if self.ctx.notify_config.enable_notify and self.ctx.push_service.push_config.send_image:
                    self.album_token = ALBUM.set(self.album)
            except Exception as exc:
                log.warning('未能确认图片开关，跳过截图 %s', type(exc).__name__)
        return self

    def render(self) -> tuple[str, str]:
        ok = self.complete and all(v is True for v in self.results.values())
        title = f'绝区零 · {self.label} · ' + ('已完成' if ok else '未完成')
        elapsed = max(0, round(time.monotonic() - self.started))
        self.elapsed = elapsed
        minutes, seconds = divmod(elapsed, 60)
        end = datetime.now().astimezone()
        stamp = f'{self.started_at:%m/%d %H:%M}–{end:%H:%M}'
        done = sum(v is True for v in self.results.values())
        lines = [f'{stamp} · 用时 {minutes}分{seconds:02d}秒']
        if self.results:
            lines[0] += f' · 完成 {done}/{len(self.results)} 项'
        elif ok:
            lines.append('本轮没有待执行项目')
        for state, label in [(False, '失败'), (None, '未核实')]:
            names = [NAMES.get(k, '其他任务') for k, v in self.results.items() if v is state]
            if names:
                lines.append(label + ' · ' + '、'.join(names))
        if self.reason:
            lines.append(self.reason)
        elif not self.complete and not any(v is False for v in self.results.values()):
            lines.append('本轮中断，请检查运行记录')

        login = [f'月卡 · {s.text}' for s in self.album if s.page == '月卡']
        if login:
            lines.extend(['', '**签到与月卡**', *login])

        if 'charge_plan' in self.results and self.power_summary is not None:
            lines.extend(['', '**体力刷本**'])
            try:
                lines.extend(self.power_summary.render().splitlines())
                for i, shot in enumerate((s for s in self.album if s.page == '战斗结算'), 1):
                    if shot.text:
                        lines.append(f'第 {i} 场 · {shot.text}')
            except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError):
                lines.append('本轮电量结算未核实')

        for header, jobs in [('日常', ('daily_signin', 'random_play', 'coffee')),
                             ('奖励复核', ('engagement_reward', 'email', 'city_fund', 'ridu_weekly'))]:
            rows = []
            for job in jobs:
                if job not in self.results:
                    continue
                rows.append(describe(job, NAMES[job], self.details, self.results[job]))
                for shot in self.album:
                    if (shot.page.removesuffix('奖励') in JOBS[job] and '×' in shot.text
                            and (shot.page.endswith('奖励') or shot.page == '咖啡')):
                        rows.append(shot.text)
            if rows:
                lines.extend(['', f'**{header}**', *rows])
        other = sum(k not in NAMES and v is True for k, v in self.results.items())
        if other:
            lines.append(f'另有 {other} 项任务已完成')
        if self.closed:
            lines.extend(['', '游戏已退出'])
        elif self.launched:
            lines.extend(['', '游戏退出状态未核实'])
        return title, '\n'.join(
            line if not i or not line or line.startswith('**') or line.startswith('游戏') else f'- {line}'
            for i, line in enumerate(lines)
        )

    def image(self) -> MatLike | None:
        if not self.album:
            return None
        try:
            from zzz_od.application.one_dragon_app.round_card import draw_card

            data = self.power_summary.current() if 'charge_plan' in self.results and self.power_summary is not None else {}
            return draw_card(self, data)
        except Exception as exc:
            log.warning('结算长图生成失败，仅推送文字 %s', type(exc).__name__)
            return None

    def __exit__(
        self, exc_type: type[BaseException] | None,
        exc_value: BaseException | None, tb: TracebackType | None,
    ) -> None:
        if self.token is None:
            return
        if self.album_token is not None:
            ALBUM.reset(self.album_token)
        if self.detail_token is not None:
            DETAILS.reset(self.detail_token)
        QQ_ROUND.reset(self.token)
        self.token = None
        if exc_type is not None:
            self.complete = False
            self.reason = '本轮中断，请检查运行记录'
        try:
            if self.ctx.notify_config.enable_notify:
                self.ctx.push_service.push_async(*self.render(), image=self.image(), channel_id='QQ_BOT')
        except Exception as exc:
            log.warning('QQ 汇总未确认送达，不重复推送 %s', type(exc).__name__)
