"""整轮 QQ 截图。只接收已识别的游戏区域，绝不抓取桌面。"""
from __future__ import annotations

import re
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

from one_dragon.utils.log_utils import log

# 领取按钮单独裁剪，邮件正文、账号、聊天和屏幕边缘不进入回执。
REGIONS = {
    '月卡': (603, 235, 1280, 712),
    '每日抽签': (276, 120, 1644, 938),
    '盲盒': (510, 150, 1410, 883),
    '录像店': (360, 139, 1830, 930),
    '营业确认': (430, 310, 1490, 764),
    '咖啡': (470, 322, 1450, 822),
    '电量': (1220, 35, 1770, 110),
    '战斗结算': (735, 157, 1880, 910),
    '成长任务': (352, 150, 1886, 900),
    '等级回馈': (300, 120, 1856, 882),
    '丽都周纪': (1515, 118, 1886, 971),
    '活跃度': (303, 205, 1793, 386),
    '邮件': (38, 965, 358, 1066),
}
JOBS = {
    '__open__': ('月卡',), 'email': ('邮件',),
    'daily_signin': ('盲盒', '每日抽签'), 'random_play': ('录像店', '营业确认'),
    'coffee': ('咖啡',), 'charge_plan': ('电量', '战斗结算'),
    'city_fund': ('成长任务', '等级回馈'), 'ridu_weekly': ('丽都周纪',),
    'engagement_reward': ('活跃度',),
}
for _page in ('邮件', '成长任务', '等级回馈', '丽都周纪', '活跃度'):
    REGIONS[_page + '奖励'] = (211, 345, 1709, 767)


@dataclass
class Shot:
    page: str
    text: str
    jpeg: bytes = field(repr=False)


ALBUM: ContextVar[list[Shot] | None] = ContextVar('zzz_album', default=None)


def capture(page: str, rgb: np.ndarray, text: str = '', *, repeat: bool = False) -> None:
    """在已有帧上裁剪。只替换同一页面，战斗及各次电量读数按顺序保留。"""
    album = ALBUM.get()
    if album is None or page not in REGIONS:
        return
    try:
        # 部分战斗结算素材省略了底部 40 像素，右侧奖励栏位置保持不变。
        if not isinstance(rgb, np.ndarray) or rgb.dtype != np.uint8:
            return
        if rgb.shape != (1080, 1920, 3) and not (page == '战斗结算' and rgb.shape == (1040, 1920, 3)):
            return
        x, y, right, bottom = REGIONS[page]
        roi = rgb[y:bottom, x:right]
        if roi.max() < 48:
            return
        if roi.shape[1] > 990:
            roi = cv2.resize(roi, (990, round(990 * roi.shape[0] / roi.shape[1])), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode('.jpg', cv2.cvtColor(roi, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 91])
        if not ok:
            return
        shot = Shot(page, ' '.join(text.split())[:65], buf.tobytes())
        if not repeat:
            for i, old in enumerate(album):
                if old.page == page:
                    album[i] = shot
                    return
        album.append(shot)
    except Exception as exc:
        log.warning('忽略不可用的结算画面 %s', type(exc).__name__)


def item_lines(rgb: np.ndarray, ocr: Any, battle: bool) -> str:
    """只认同一列的数量和名称。结算页没有文字名称，仅标出可见物品格的数量。"""
    roi = rgb[387:764, 1290:1850] if battle else rgb[465:690, 276:1644]
    labels = ocr.run_ocr(cv2.resize(roi, None, fx=1.5, fy=1.5), threshold=0.82)
    hits = [(name.strip(), m.center.x / 1.5, m.center.y / 1.5)
            for name, matches in labels.items() for m in matches]
    numbers = [(v, x, y) for v, x, y in hits if re.fullmatch('[1-9][0-9]{0,5}', v)]
    if battle:
        # 同一画面内，拆解奖励栏的有无会改变第一排纵坐标。
        slots = [(round((x - 95) / 125), y, v) for v, x, y in numbers
                 if abs((x - 95 + 62) % 125 - 62) < 14 and any(abs(y - line) < 11 for line in (191, 257, 348))]
        if slots and len(slots) <= 8:
            return '可见数量 ' + ' / '.join(v for _, _, v in sorted(slots, key=lambda s: (s[1] > 300, s[0])))
        return ''
    parts = []
    for name, x, y in sorted(hits, key=lambda v: v[1]):
        if not 168 <= y <= 200 or not re.fullmatch(r'[\u4e00-\u9fff]{2,12}', name):
            continue
        amounts = [v for v, nx, ny in numbers if abs(nx - x) < 19 and 25 < y - ny < 48]
        if len(amounts) == 1:
            parts.append(f'{name} ×{amounts[0]}')
    return '、'.join(parts)


def reward(page: str, rgb: np.ndarray, ocr: Any, text: str = '') -> None:
    if ALBUM.get() is None:
        return
    try:
        items = item_lines(rgb, ocr, page == '战斗结算')
        if items:
            text = ' · '.join(filter(None, [text, items]))
    except Exception as exc:
        log.warning('奖励数量未识别 %s', type(exc).__name__)
    capture(page, rgb, text, repeat=page in ('战斗结算', '咖啡'))
