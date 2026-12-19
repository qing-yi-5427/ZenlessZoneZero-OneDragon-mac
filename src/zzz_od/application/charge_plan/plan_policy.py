"""体力页面、定时入口与原生副本共用的计划规则。"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from one_dragon.utils.os_utils import get_work_dir
from zzz_od.application.charge_plan.charge_plan_config import (
    CardNumEnum,
    ChargePlanItem,
    RestoreChargeEnum,
)

if TYPE_CHECKING:
    from zzz_od.game_data.compendium import CompendiumService


@cache
def tiered_materials() -> dict:
    """三档库存识别能力表，不包含个人目标和库存。"""
    path = Path(get_work_dir()) / 'assets/game_data/charge_materials.yml'
    return yaml.safe_load(path.read_text(encoding='utf-8'))


def validate_plan(
    items: list[ChargePlanItem], catalog: CompendiumService, *,
    loop: bool, restore: str, scheduled: bool = False, follow_agent: bool = False,
) -> None:
    """仅接受当前手册提供的选项。无人值守和余电计划只使用普通电量。"""
    if type(follow_agent) is not bool:
        raise ValueError('目标来源无效')
    if not items and not follow_agent:
        raise ValueError('体力计划为空')
    if any(type(p.use_remaining) is not bool for p in items):
        raise ValueError('默认副本选项无效')
    fills = [p for p in items if p.use_remaining]
    if len(fills) > 1:
        raise ValueError('只能指定一个默认副本')
    if (scheduled or fills or follow_agent or any(p.stock_goal for p in items)) and (loop is not False or restore != RestoreChargeEnum.NONE.value.value):
        raise ValueError('定时、库存、特训或默认副本需要关闭循环，恢复电量选择不使用')
    seen = set()
    categories = {c.value for c in catalog.get_charge_plan_category_list()}
    for p in items:
        if not isinstance(p.plan_id, str) or not p.plan_id or p.plan_id in seen:
            raise ValueError('计划标识重复或缺失')
        seen.add(p.plan_id)
        if p.tab_name != '训练' or p.category_name not in categories:
            raise ValueError('未找到训练分类')
        types = catalog.get_charge_plan_mission_type_list(p.category_name)
        if p.mission_type_name not in ({c.value for c in types} or {''}):
            raise ValueError('副本与分类不匹配')
        missions = catalog.get_charge_plan_mission_list(p.category_name, p.mission_type_name) if types else []
        if p.mission_name not in ({c.value for c in missions} or {None}):
            raise ValueError('关卡与副本类型不匹配')
        if any(type(n) is not int or n < 0 for n in (p.run_times, p.plan_times)):
            raise ValueError('计划次数和已运行次数必须是非负整数')
        if p.category_name == '实战模拟室' and p.card_num not in {c.value.value for c in CardNumEnum}:
            raise ValueError('卡片数量无效')
        if type(p.stock_goal) is not bool or (p.use_remaining and p.stock_goal):
            raise ValueError('库存目标不能同时用作默认副本')
        if p.stock_goal and not follow_agent:
            if p.category_name not in ('实战模拟室', '专业挑战室') or p.is_agent_plan or p.mission_type_name == '自定义模板':
                raise ValueError('库存目标需要选择模拟室或专业挑战室的具体关卡')
            if not isinstance(p.material_name, str) or not p.material_name.strip():
                raise ValueError('请填写游戏内材料全名')
            from zzz_od.application.charge_plan.stock_goal import limits

            if len(limits(p.target_quantity)) == 3:
                spec = tiered_materials().get(p.material_name)
                if not spec or p.category_name != '实战模拟室' or p.mission_name != spec['mission']:
                    raise ValueError('本关卡或材料未配置三档识别，请填写单一持有量')
        if p.use_remaining and (p.is_agent_plan or p.mission_type_name == '自定义模板' or p.category_name == '合成电池'):
            raise ValueError('方案培养、自定义模板与合成电池需要指定次数')


def next_with_remaining(items: list[ChargePlanItem], power: int) -> ChargePlanItem | None:
    """优先普通行，余电行单场执行。临时卡数和次数不能写回界面。"""
    remaining = None
    stock = None
    for p in items:
        if p.skipped:
            continue
        if p.use_remaining:
            remaining = p
        elif p.stock_goal:
            if stock is None:
                stock = p
        elif p.run_times < p.plan_times:
            return p
    remaining = stock or remaining
    if remaining is None or power < remaining.estimated_charge_power:
        return None
    item = replace(remaining, plan_times=remaining.run_times + 1)
    if item.category_name == '实战模拟室' and item.card_num == CardNumEnum.DEFAULT.value.value:
        item.adaptive_cards = True
        item.card_num = str(min(5, power // 20))
    return item


def scheduled_items(data: dict, catalog: CompendiumService) -> list[ChargePlanItem]:
    """从页面保存的 YAML 解析定时任务，不接受任意坐标、指令或手册以外的关卡。"""
    if not isinstance(data, dict) or not isinstance(data.get('plan_list'), list):
        raise ValueError('体力计划格式无效')
    items = []
    for row in data['plan_list']:
        if not isinstance(row, dict) or not {'category_name', 'mission_type_name'} <= row.keys():
            raise ValueError('体力计划缺少分类')
        item = ChargePlanItem.from_dict({'mission_name': None, **row})
        items.append(item)
    validate_plan(items, catalog, loop=data.get('loop', True),
                  restore=data.get('restore_charge', '不使用'), scheduled=True,
                  follow_agent=data.get('follow_agent', False))
    return items


def rotate_material(item: ChargePlanItem, day: str, anchor: str) -> ChargePlanItem:
    """按游戏日轮换，不以程序启动次数或自然日零点计数。"""
    names = ('调查专项', '音擎专项', '赏金专项')
    delta = datetime.strptime(day, '%Y%m%d') - datetime.strptime(anchor, '%Y%m%d')
    return replace(item, category_name='实战模拟室', mission_type_name='基础材料',
                   mission_name=names[delta.days % len(names)], plan_id=None)


def patrol_bonus(item: ChargePlanItem, plans: list[ChargePlanItem], times: int) -> ChargePlanItem | None:
    """相同关卡的多倍巡防只占用当天剩余配额，保留界面里的原始计划次数。"""
    matches = [
        p for p in plans if p.uid == item.uid and not p.use_remaining and not p.stock_goal
    ]
    if not matches:
        return replace(item, plan_id=None, run_times=0, plan_times=times)
    for p in matches:
        if p.plan_times > p.run_times:
            return replace(p, plan_times=min(p.plan_times, p.run_times + times))
    return None
