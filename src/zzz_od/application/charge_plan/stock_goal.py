"""读取奖励详情中的当前持有量，不执行兑换或合成。"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import TYPE_CHECKING

import cv2

from one_dragon.base.geometry.point import Point
from one_dragon.utils.os_utils import get_work_dir
from zzz_od.application.charge_plan.plan_policy import tiered_materials
from zzz_od.auto_battle.playcover_native import active, press
from zzz_od.context.playcover_keyboard import KeyboardScreens

if TYPE_CHECKING:
    from cv2.typing import MatLike

    from zzz_od.application.charge_plan.charge_plan_config import ChargePlanItem
    from zzz_od.context.zzz_context import ZContext


def limits(value: int | str) -> tuple[int, ...]:
    """单项取绝对库存，三档按基础、进阶、特化顺序。"""
    if not re.fullmatch(r'[0-9]{1,7}(?:/[0-9]{1,7}/[0-9]{1,7})?', str(value)):
        raise ValueError('请填写目标持有量或三档数量')
    nums = tuple(map(int, str(value).split('/')))
    if not any(nums):
        raise ValueError('目标库存不能全为零')
    return nums


def needed(stock: tuple[int, ...], goal: tuple[int, ...]) -> int:
    if len(stock) != len(goal):
        raise ValueError('库存档位不匹配')
    if len(goal) == 1:
        return max(0, goal[0] - stock[0])
    green, blue, purple = stock
    low, mid, high = goal
    if not all(0 <= count <= 9999 for count in stock):
        raise ValueError('三档材料持有量异常')
    if green < low:
        raise ValueError('基础材料未达标，无法按高阶副本折算')
    return max(0, mid + 3 * max(0, high - purple) - blue - (green - low) // 3)


def parse_quantity(text: str, name: str) -> int:
    normalized = ''.join(text.split()).replace('：', ':')
    label = name.replace('：', ':').replace(' ', '')
    m = re.fullmatch(r'(?:高维数据:)?' + re.escape(label) + r'当前拥有[×xX]([0-9]{1,8})', normalized)
    if not m:
        raise ValueError('材料名或持有数量未确认')
    return int(m[1])


class StockReader(KeyboardScreens):
    def __init__(self, ctx: ZContext) -> None:
        self.ctx = ctx

    def frame(self) -> MatLike:
        if not active(self.ctx):
            raise ValueError('游戏不在前台')
        im = self.ctx.controller.screenshot()[1]
        if im is None or im.shape[:2] != (1080, 1920):
            raise ValueError('无法读取材料画面')
        return im

    def read(self, box: tuple[int, int, int, int]) -> str:
        x, y, r, b = box
        return ''.join(self.ctx.ocr.run_ocr(self.frame()[y:b, x:r])).replace(' ', '')

    def tap(self, x: int, y: int, delay: float = 1.0) -> None:
        point = Point(x, y)
        if not self.available(point) or not self.ctx.controller.click(point):
            raise ValueError('材料确认点击未送达')
        time.sleep(delay)

    def quantity(self, name: str, box: tuple[int, int, int, int]) -> int:
        a = parse_quantity(self.read(box), name)
        time.sleep(0.18)
        if parse_quantity(self.read(box), name) != a:
            raise ValueError('库存两次读数不一致')
        return a

    def basic(self, name: str) -> int:
        """低阶芯片不在最高难度奖励详情中，单独从仓库核对。"""
        if self.page(self.frame()) != '大世界-普通':
            raise ValueError('不在街区')
        press(self.ctx, 'esc', 2.2)
        if self.read((1042, 996, 1196, 1076)) != '仓库':
            raise ValueError('未找到仓库')
        self.tap(1124, 972, 1.6)
        if '音擎仓库' not in self.read((32, 88, 449, 190)):
            raise ValueError('未确认仓库')
        self.tap(1640, 168)
        if self.read((34, 90, 265, 192)) != '材料道具':
            raise ValueError('未找到材料页')
        icon_id = tiered_materials()[name]['basic_icon']
        path = Path(get_work_dir()) / 'assets/template/playcover' / icon_id / 'raw.png'
        raw = cv2.imread(str(path))
        if raw is None:
            raise ValueError('基础芯片模板不可用')
        icon = cv2.resize(raw, None, fx=0.8, fy=0.8)
        scores = cv2.matchTemplate(cv2.cvtColor(self.frame()[182:959, 68:1358], cv2.COLOR_RGB2BGR),
                                   icon, cv2.TM_CCOEFF_NORMED)
        _, score, _, (x, y) = cv2.minMaxLoc(scores)
        if score < 0.91:
            raise ValueError('未找到基础芯片')
        self.tap(x + 119, y + 218)
        count = self.quantity('基础' + name, (1377, 262, 1669, 463))
        for box, label in [((34, 90, 265, 192), '材料道具'), ((1042, 996, 1196, 1076), '仓库')]:
            if self.read(box) != label:
                raise ValueError('仓库画面变化')
            press(self.ctx, 'esc', 1.9)
        if self.page(self.frame()) != '大世界-普通':
            raise ValueError('核对基础材料后未回到街区')
        return count

    def simulation(self, item: ChargePlanItem) -> tuple[int, ...]:
        if self.read((89, 987, 310, 1072)) != '挑战奖励':
            raise ValueError('未找到挑战奖励')
        self.tap(200, 1028)
        tiers = len(limits(item.target_quantity)) == 3
        values = [item.basic_quantity] if tiers else []
        names = ['进阶' + item.material_name, '特化' + item.material_name] if tiers else [item.material_name]
        for name in names:
            if self.read((426, 189, 765, 277)) != '挑战奖励':
                raise ValueError('奖励预览未确认')
            labels = self.ctx.ocr.run_ocr(self.frame()[327:835, 480:1480])
            hits = [m.center for word, matches in labels.items() if word.replace(' ', '') == name for m in matches]
            if len(hits) != 1:
                raise ValueError('未唯一识别目标材料')
            center = hits[0]
            self.tap(480 + center.x - 100, 327 + center.y)
            box = (597, 402, 941, 493)
            if name not in self.read(box):
                box = (511, 358, 997, 495)
            values.append(self.quantity(name, box))
            self.tap(363, 538)
        if self.read((426, 189, 765, 277)) != '挑战奖励':
            raise ValueError('未回到奖励预览')
        self.tap(1436, 217)
        return tuple(values)

    def expert(self, item: ChargePlanItem) -> tuple[int, ...]:
        if self.read((1542, 972, 1785, 1044)) != '下一步':
            raise ValueError('专业挑战室未就绪')
        self.tap(1255, 789)
        count = self.quantity(item.material_name, (511, 358, 997, 495))
        self.tap(376, 538)
        return (count,)


def stock_met(ctx: ZContext, item: ChargePlanItem) -> bool:
    reader = StockReader(ctx)
    if not item.stock_reading:
        if item.category_name == '实战模拟室':
            item.stock_reading = reader.simulation(item)
        else:
            item.stock_reading = reader.expert(item)
    target = limits(item.target_quantity)
    missing = needed(item.stock_reading, target)
    if missing and item.adaptive_cards:
        # 三档按进阶当量估算，临近目标时只打一张，下一场重新读库存。
        cap = max(1, missing // 6) if len(target) == 3 else 1
        item.card_num = str(min(int(item.card_num), cap))
    return missing == 0
