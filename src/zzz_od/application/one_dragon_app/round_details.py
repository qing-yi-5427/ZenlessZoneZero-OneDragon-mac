"""只在本轮执行上下文内汇集已经核对的日常明细。"""
from __future__ import annotations

from contextvars import ContextVar

DETAILS: ContextVar[dict[str, str] | None] = ContextVar('zzz_round_details', default=None)

PAGES = {
    'email': ('邮件',),
    'city_fund': ('成长任务', '等级回馈'),
    'ridu_weekly': ('丽都周纪',),
    'engagement_reward': ('活跃度',),
    'coffee': ('咖啡',),
    'random_play': ('录像店',),
    'daily_signin': ('每日抽签',),
}


def note(page: str, text: str) -> None:
    records = DETAILS.get()
    if records is not None and isinstance(text, str):
        records[page] = ' '.join(text.split())[:80]


def describe(job: str, name: str, details: dict[str, str], success: bool | None) -> str:
    pages = PAGES.get(job, ())
    if not any(page in details for page in pages):
        return name + ' · ' + ('流程完成，领取情况未核实' if success and job in (
            'email', 'city_fund', 'ridu_weekly', 'engagement_reward'
        ) else '已完成' if success else '未完成' if success is False else '未核实')
    if job == 'city_fund':
        if all(details.get(p) == '无待领' for p in pages):
            return '丽都城募 · 成长任务、等级回馈均无待领'
        return '丽都城募 · ' + '，'.join(p + details.get(p, '未核实') for p in pages)
    return name + ' · ' + details[pages[0]]
