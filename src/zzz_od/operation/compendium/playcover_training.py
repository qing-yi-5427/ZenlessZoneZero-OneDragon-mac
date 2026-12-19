"""PlayCover 键鼠布局下的关卡与卡数核对。"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from one_dragon.base.geometry.point import Point

if TYPE_CHECKING:
    from cv2.typing import MatLike

    from zzz_od.context.zzz_context import ZContext


def _words(ctx: ZContext, im: MatLike, x: int, y: int, right: int, bottom: int) -> str:
    return ''.join(ctx.ocr.run_ocr(im[y:bottom, x:right])).replace(' ', '')


def patrol_button(ctx: ZContext, im: MatLike, title_y: int) -> Point | None:
    """活动横幅会改变行高。只接受目标行自己的费用和按钮。"""
    if not 330 <= title_y <= 820:
        return None
    if _words(ctx, im, 1443, title_y - 36, 1561, title_y + 43) != '60':
        return None
    top = title_y + 45
    results = ctx.ocr.run_ocr(im[top:title_y + 125, 1350:1620])
    buttons = [
        m.center + Point(1350, top)
        for word, matches in results.items() if word.replace(' ', '') == '前往'
        for m in matches
    ]
    if len(buttons) != 1 or abs(buttons[0].y - title_y - 85) > 18:
        return None
    return buttons[0]


def random_cards(ctx: ZContext, im: MatLike, *, editing: bool) -> int | None:
    """只改随机敌人的数量，无法确认编辑页、槽位或费用时不保存。"""
    if editing:
        if _words(ctx, im, 528, 102, 788, 181) != '随机怪物卡':
            return None
        fee = _words(ctx, im, 1410, 978, 1589, 1071)
    else:
        if _words(ctx, im, 315, 982, 616, 1073) != '随机敌人ON':
            return None
        fee = _words(ctx, im, 1493, 984, 1627, 1074)
    match = re.fullmatch(r'\d{1,3}/(20|40|60|80|100)', fee)
    if not match:
        return None
    count = int(match[1]) // 20
    if editing:
        for i, y in enumerate((177, 332, 487, 642, 797)):
            gold = (im[y - 48:y + 48, 266:461, 0] > 112).mean()
            if (i < count and gold < 0.60) or (i >= count and gold > 0.10):
                return None
    return count
