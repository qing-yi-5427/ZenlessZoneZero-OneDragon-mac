"""从训练手册读取游戏内特训目标。信息不足时停止，不把识别失败解释为达标。"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING

from one_dragon.base.geometry.point import Point
from one_dragon.utils import cv2_utils
from zzz_od.application.charge_plan.charge_plan_config import ChargePlanItem
from zzz_od.auto_battle.playcover_native import active
from zzz_od.game_data.agent import AgentEnum
from zzz_od.operation.compendium.tp_by_compendium import TransportByCompendium

if TYPE_CHECKING:
    from cv2.typing import MatLike

    from zzz_od.context.zzz_context import ZContext


def confirm_agent(text: str, expected: str) -> None:
    """不自动改写游戏账号中的特训目标。"""
    label = ''.join(text.split())
    if '未选择目标' in label or '未设置' in label or '特训目标' not in label:
        raise ValueError('没有确认游戏内特训目标')
    name = label.replace('特训目标', '').strip('：:')
    if not expected and name not in {agent.value.agent_name for agent in AgentEnum}:
        raise ValueError('无法辨认当前特训角色')
    if not name or (expected and name != expected):
        raise ValueError('特训目标未确认或角色不符')


def rows(ctx: ZContext, im: MatLike, category: str, agent: str) -> dict[str, bool]:
    """用手册的真实行名和同一行的角色徽标配对。"""
    if im is None or im.shape[:2] != (1080, 1920):
        raise ValueError('训练画面尺寸异常')
    confirm_agent(''.join(ctx.ocr.run_ocr(im[316:445, 160:450])), agent)
    catalog = ctx.compendium_service.get_mission_type_list_data('训练', category)
    names = {
        n: t.mission_type_name for t in catalog if not t.is_agent_plan
        for n in (t.mission_type_name, *t.alias_list)
    }
    hits = ctx.ocr.run_ocr(im[308:955, 490:1115])
    area = '目标列表-训练' + ('-恶名狩猎' if category == '恶名狩猎' else '')
    rect = ctx.screen_loader.get_area('快捷手册', area).rect
    badges = cv2_utils.find_character_avatars(im[rect.y1:1010, rect.x1:rect.x2], min_area=800)
    centers = [rect.y1 + y + h // 2 for _, y, w, h in badges if w >= 20 and 22 <= h <= 70]
    found = {}
    unmatched = set(centers)
    for word, matches in hits.items():
        name = names.get(word.replace(' ', ''))
        if name is None or matches.max is None:
            continue
        y = 308 + matches.max.center.y
        if not rect.y1 - 40 <= y <= 896:
            continue
        markers = {pos for pos in centers if -30 <= pos - y <= 120}
        if len(markers) > 1 or not markers <= unmatched:
            raise ValueError('特训头像对应的关卡不唯一')
        unmatched.difference_update(markers)
        found[name] = bool(markers)
    if unmatched and not any(found.values()):
        raise ValueError('无法核对特训头像所在行')
    return found


def training_target(ctx: ZContext, agent: str) -> ChargePlanItem | None:
    """只在全部可刷分类覆盖完整、两帧均无标记时才允许默认副本。"""
    for category in ('实战模拟室', '专业挑战室', '区域巡防', '恶名狩猎'):
        if not active(ctx) or not TransportByCompendium(ctx, '训练', category).execute().success:
            raise ValueError('无法进入特训分类')
        pending = {
            t.mission_type_name for t in ctx.compendium_service.get_mission_type_list_data('训练', category)
            if not t.is_agent_plan and t.mission_type_name != '自定义模板'
        }
        if not pending:
            raise ValueError('特训关卡目录为空')
        for _ in range(len(pending) + 3):
            first = rows(ctx, ctx.controller.screenshot()[1], category, agent)
            time.sleep(0.25)
            second = rows(ctx, ctx.controller.screenshot()[1], category, agent)
            if not first or first != second:
                raise ValueError('特训列表未稳定或有遮挡')
            for name, marked in first.items():
                if marked and name in pending:
                    return ChargePlanItem(
                        category_name=category, mission_type_name=name,
                        mission_name='代理人方案培养' if category == '实战模拟室' else None,
                        guarded_cards=True, card_num='1' if category == '实战模拟室' else '默认数量',
                    )
            pending.difference_update(first)
            if not pending:
                break
            if not active(ctx):
                raise ValueError('特训手册已失焦')
            ctx.controller.drag_to(start=Point(980, 815), end=Point(980, 460), duration=0.65)
            time.sleep(1)
        if pending:
            raise ValueError('未完整核对特训列表')
    return None
