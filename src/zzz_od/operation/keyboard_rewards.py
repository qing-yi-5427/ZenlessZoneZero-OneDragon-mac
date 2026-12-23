"""键鼠布局的免费奖励复查。未知页面一律不按领取按钮。"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import cv2
import numpy as np

from one_dragon.base.geometry.point import Point
from one_dragon.utils.log_utils import log
from zzz_od.application.one_dragon_app.round_album import capture as save_receipt
from zzz_od.application.one_dragon_app.round_album import reward
from zzz_od.application.one_dragon_app.round_details import DETAILS, note
from zzz_od.auto_battle.playcover_native import active

if TYPE_CHECKING:
    from cv2.typing import MatLike

    from zzz_od.context.zzz_context import ZContext
    from zzz_od.operation.zzz_operation import ZOperation

UNKNOWN = '状态未确认'
EMPTY = '无待领奖励'
READY = '可以领取'


def daily_marks(ctx: ZContext, image: MatLike) -> list[int]:
    """按档位分别匹配，不用最高档推断低档。"""
    if image is None or image.shape[:2] != (1080, 1920):
        return []
    found = []
    for value, x in enumerate((750, 1023, 1296, 1568), start=1):
        slot = image[259:337, x - 39 : x + 39]
        matched = ctx.tm.match_template(
            slot, 'compendium', 'completed', threshold=0.77
        ).max
        if (
            matched
            and abs(matched.center.x - 39) <= 6
            and abs(matched.center.y - 39) <= 6
        ):
            found.append(value * 100)
    return found


def _fraction(im, low, high):
    return float(
        (cv2.inRange(cv2.cvtColor(im, cv2.COLOR_RGB2HSV), low, high) > 0).mean()
    )


def _button(im):
    # 禁用按钮的文字亮度约为 102。近乎全黑、加载中或转场时不推断为已领。
    bright = np.max(im, axis=2)
    if (bright > 177).mean() > 0.055:
        return READY
    if 85 <= np.percentile(bright, 98) <= 127 and (bright < 60).mean() > 0.14:
        return EMPTY
    return UNKNOWN


def weekly_rows(image):
    """右侧五行，绿色进度圆点表示已达标，逐行查奖励图标右上方的两个勾。"""
    result = []
    for i in range(5):
        y = 313 + i * 125
        # 未达到也要看到该行的积分图标，不能把空白或遮挡当成奖励已领完。
        if (
            _fraction(image[y - 20 : y + 12, 1522:1567], (12, 100, 150), (38, 255, 255))
            < 0.06
        ):
            result.append(UNKNOWN)
            continue
        dot = image[y - 10 : y + 8, 1591:1606]
        green = (36, 105, 90), (80, 255, 255)
        if _fraction(dot, *green) >= 0.20:
            marks = [
                _fraction(image[y - 57 : y - 30, x - 16 : x + 17], *green)
                for x in (1704, 1775)
            ]
            result.append('已领取' if min(marks) > 0.13 else READY)
        elif (dot.max(axis=2) < 80).mean() > 0.80:
            result.append('未达到')
        else:
            result.append(UNKNOWN)
    return result


def reward_state(ctx: ZContext, image: MatLike, page: str) -> str:
    if image is None or image.shape[:2] != (1080, 1920):
        return UNKNOWN

    def text(x, y, right, bottom):
        return ''.join(ctx.ocr.run_ocr(image[y:bottom, x:right])).replace(' ', '')

    if page == '活跃度':
        if '活跃度' not in text(316, 217, 694, 361):
            return UNKNOWN
        marks = daily_marks(ctx, image)
        log.info('日常复核 活跃度已打勾 %s', marks)
        return EMPTY if len(marks) == 4 else READY
    if page == '邮件':
        if text(153, 16, 276, 88) != '邮件' or text(95, 968, 348, 1067) != '全部领取':
            return UNKNOWN
        return _button(image[1018:1042, 165:251])
    if page == '丽都周纪':
        if '积分特赏' not in text(1470, 135, 1828, 236) or '累计获取积分' not in text(
            1460, 862, 1840, 951
        ):
            return UNKNOWN
        rows = weekly_rows(image)
        log.info('日常复核 周纪可见档位 %s', rows)
        if UNKNOWN in rows:
            return UNKNOWN
        return READY if READY in rows else EMPTY
    if page not in ('成长任务', '等级回馈'):
        return UNKNOWN
    tabs = text(1154, 5, 1850, 105)
    if not all(label in tabs for label in ('等级回馈', '成长任务', '城募赠礼')):
        return UNKNOWN
    task = page == '成长任务'
    x = 1505 if task else 1283
    if _fraction(image[30:67, x - 65 : x + 65], (20, 110, 135), (39, 255, 255)) < 0.34:
        return UNKNOWN
    if task:
        if text(1550, 974, 1888, 1066) != '全部领取':
            return UNKNOWN
        return _button(image[1012:1045, 1660:1782])
    if '全部领取' in text(1234, 975, 1510, 1067):
        return _button(image[1009:1046, 1307:1435])
    # 等级页领完后按钮消失，必须同时看见独立的页面标记及黑色空位。
    if (
        '计划升级' in text(1545, 979, 1866, 1067)
        and '本期剩余' in text(59, 973, 507, 1068)
        and (image[1005:1044, 1281:1419].max(axis=2) < 65).mean() > 0.97
    ):
        return EMPTY
    return UNKNOWN


def recheck(op, page: str) -> str:
    """两帧相同才认可。失败不触发购买、重刷或其它兜底点击。"""
    if not active(op.ctx):
        return UNKNOWN
    initial = op.last_screenshot
    first = reward_state(op.ctx, initial, page)
    if first == UNKNOWN:
        return UNKNOWN
    time.sleep(0.24)
    if not active(op.ctx) or reward_state(op.ctx, op.screenshot(), page) != first:
        return UNKNOWN
    if page == '丽都周纪' and weekly_rows(initial) != weekly_rows(op.last_screenshot):
        return UNKNOWN
    if DETAILS.get() is not None:
        # 只观察两张已有截图，汇总失败不能影响游戏流程。
        try:
            _record_reward(op, page, first, initial)
            save_receipt(page, op.last_screenshot, DETAILS.get().get(page, ''))
        except Exception as exc:
            note(page, '奖励明细未核实')
            log.warning('奖励明细不可用 %s', type(exc).__name__)
    log.info('日常双帧复核 %s %s', page, first)
    return first


def _record_reward(op: ZOperation, page: str, state: str, initial: MatLike) -> None:
    if page == '活跃度':
        before = daily_marks(op.ctx, initial)
        after = daily_marks(op.ctx, op.last_screenshot)
        if before != after:
            note(page, '各档状态未核实')
            return
        details = DETAILS.get()
        key = '首次活跃度'
        start = details.setdefault(key, ','.join(map(str, after)))
        added = [v for v in after if str(v) not in start.split(',')]
        text = f'{len(after)}/4 档已领'
        if added:
            text += '，本轮新增 ' + '、'.join(map(str, added)) + ' 档'
        elif len(after) == 4:
            text += '（100、200、300、400）'
        elif after:
            text += '（' + '、'.join(map(str, after)) + '）'
        note(page, text)
        return

    claimed = state == EMPTY and page in getattr(op, 'reward_clicks', set())
    if page == '丽都周纪':
        rows = weekly_rows(initial)
        text = f'可见 {len(rows)} 档，已领 {rows.count("已领取")} 档'
        if '未达到' in rows:
            text += f'，{rows.count("未达到")} 档未达到'
        if READY in rows:
            text += f'，{rows.count(READY)} 档待领取'
        if claimed:
            text += '（本轮领取后复核）'
        note(page, text)
    elif state == EMPTY:
        note(page, '本轮已领，复核无剩余' if claimed else '无待领')
    else:
        note(page, '有待领，领取结果未核实')


def claim_once(op, page: str, screen: str, button: str):
    """只在目标页领取一次。等待弹窗消失后回读，避免连点。"""
    state = recheck(op, page)
    if state == EMPTY:
        return op.round_success(f'{page}已复核')
    if state == READY and page not in op.reward_clicks:
        if page == '丽都周纪':
            # 列表会滚动，领取第一个已达标但缺勾的档位。保留原有领取按钮的横坐标。
            row = weekly_rows(op.last_screenshot).index(READY)
            area = op.ctx.screen_loader.get_area(screen, button)
            clicked = (
                area is not None
                and active(op.ctx)
                and op.ctx.controller.click(
                    pos=Point(area.center.x, 314 + 125 * row), pc_alt=area.pc_alt
                )
            )
        else:
            clicked = op.round_by_find_and_click_area(
                op.last_screenshot, screen, button
            ).is_success
        if clicked:
            op.reward_clicks.add(page)
            return op.round_retry('领取后回读', wait=1.2)
    if (
        state == UNKNOWN
        and page in op.reward_clicks
        and page + '弹窗' not in op.reward_clicks
    ):
        image = op.last_screenshot
        if image is not None and active(op.ctx):
            text = ''.join(op.ctx.ocr.run_ocr(image[145:895, 360:1560])).replace(
                ' ', ''
            )
            if any(t in text for t in ('获得', '领取成功', '奖励详情')) and not any(
                t in text
                for t in ('删除', '购买', '消耗', '支付', '升级计划', '解锁', '是否')
            ):
                confirm = {
                    '邮件': ('邮件', '确认'),
                    '丽都城募': ('丽都城募', '按钮-确认'),
                }.get(screen, ('快捷手册', '活跃度奖励-确认'))
                result = op.round_by_find_and_click_area(image, *confirm)
                if result.is_success:
                    reward(page + '奖励', image, op.ctx.ocr)
                    op.reward_clicks.add(page + '弹窗')
                    return op.round_retry('确认奖励后回读', wait=1)
    return op.round_retry(f'{page}领取未核实', wait=0.6)
