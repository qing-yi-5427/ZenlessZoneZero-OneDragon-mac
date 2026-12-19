"""PlayCover 下的绝区零界面识别，保留原有桌面布局。"""

from copy import copy

import cv2
import numpy as np
from cv2.typing import MatLike

from one_dragon.base.geometry.rectangle import Rect
from one_dragon.base.matcher.match_result import MatchResult, MatchResultList
from one_dragon.base.matcher.template_matcher import TemplateMatcher
from one_dragon.base.screen.screen_area import ScreenArea
from one_dragon.base.screen.screen_loader import ScreenContext

# 在游戏内容归一到 1920×1080 后测得。图标大小相同的两个布局，中心位置可能不同。
ICON_CENTERS: dict[tuple[str, str], tuple[int, int]] = {
    ('menu', 'back'): (145, 64),
    ('menu', 'dynamic_wallpaper'): (144, 802),
    ('normal_world', 'function_menu'): (1799, 94),
    ('normal_world', 'preset_config'): (1121, 91),
    ('normal_world', 'compendium'): (1358, 102),
    ('normal_world', 'map'): (1681, 357),
    ('battle', 'btn_normal_attack'): (1565, 809),
    ('battle', 'btn_menu'): (114, 92),
}

ICON_SCALES: dict[tuple[str, str], float] = {
    ('normal_world', 'map'): 1.8,
    ('battle', 'btn_normal_attack'): 2.025,
    ('battle', 'btn_menu'): 1.2,
}


PLAYCOVER_AREAS: dict[tuple[str, str], tuple[int, int, int, int]] = {
    ('地图', '确认'): (1055, 599, 1304, 731),
    ('快捷手册', '活跃度奖励-确认'): (867, 746, 1099, 799),
    ('打开游戏', '点击进入游戏'): (757, 823, 1163, 946),
    ('贝果-退出确认', '提示'): (336, 378, 1584, 582),
    ('贝果-退出确认', '确认'): (984, 595, 1353, 707),
    ('贝果-局内', '搜查返回'): (91, 25, 193, 101),
    ('贝果-仓库', '放入仓库'): (223, 951, 571, 1058),
    ('贝果-仓库', '返回研究站'): (1550, 968, 1858, 1040),
    ('贝果-仓库', '背包数量'): (350, 144, 494, 205),
    ('贝果-仓库', '仓库数量'): (1118, 251, 1294, 321),
    ('贝果-仓库', '齿轮硬币余额'): (1596, 245, 1817, 318),
    ('贝果-结算', '失败'): (765, 23, 1158, 137),
    ('贝果-结算', '地图'): (529, 697, 911, 796),
    ('贝果-结算', '继续'): (810, 928, 1110, 1045),
    ('贝果-局内', '计时'): (1530, 69, 1753, 134),
    ('贝果-局内', '调查收益'): (1752, 333, 1918, 387),
    ('贝果-局内', '定位小地图'): (1406, 159, 1657, 410),
    ('贝果-局内', '大地图图例'): (1538, 19, 1678, 100),
    ('贝果-局内', '大地图返回'): (88, 30, 192, 93),
    ('贝果-入场确认', '投资标题'): (850, 660, 1070, 719),
    ('贝果-入场确认', '投资金额'): (780, 719, 1140, 775),
    ('贝果-入场确认', '零投资前往空洞'): (987, 951, 1295, 1040),
    ('贝果-入场确认', '投资风险提示'): (1365, 14, 1760, 103),
    ('贝果-入场确认', '提示'): (225, 453, 1680, 575),
    ('贝果-备战', '预设组合'): (1002, 942, 1244, 1020),
    ('贝果-备战', '前往空洞'): (1525, 939, 1832, 1016),
    ('贝果-备战', '背包数量'): (1450, 844, 1579, 892),
    ('贝果-备战', '安全箱数量'): (1640, 844, 1766, 892),
    ('贝果-备战', '前往仓库'): (248, 965, 551, 1040),
    ('贝果-局内', '玩法引导标题'): (164, 142, 489, 235),
    ('贝果-局内', '玩法引导关闭'): (1620, 110, 1805, 234),
    ('贝果-选图', '前往备战'): (1460, 926, 1810, 1048),
    ('贝果-选图', '雅努斯幻境'): (171, 494, 476, 579),
    ('贝果-选图', '城郊幻境'): (182, 261, 451, 338),
    ('贝果-选图', '黑水基地'): (194, 738, 445, 801),
    ('贝果-选图', '选中地图'): (604, 146, 909, 239),
    ('贝果-选图', '常规'): (1145, 76, 1328, 151),
    ('贝果-选图', '困难'): (1368, 76, 1534, 151),
    ('贝果-选图', '高危'): (1565, 78, 1755, 143),
    ('贝果-选图', '推荐价值'): (1222, 947, 1435, 1039),
    ('贝果计划-主页面', '标题'): (1425, 147, 1635, 206),
    ('贝果计划-主页面', '前往空洞'): (1249, 875, 1510, 984),
    ('贝果计划-主页面', '拍卖大亨'): (1240, 630, 1455, 697),
}


class PlayCoverScreenContext(ScreenContext):
    """扩大文字搜索框，不修改磁盘上的公共配置。"""

    def get_area(self, screen_name: str, area_name: str) -> ScreenArea | None:
        area = super().get_area(screen_name, area_name)
        if area is None:
            return None
        if (screen_name, area_name) in PLAYCOVER_AREAS:
            box = Rect(*PLAYCOVER_AREAS[screen_name, area_name])
        elif screen_name.startswith('快捷手册') and area_name == '按钮-关闭':
            box = Rect(1773, 217, 1851, 295)
        elif screen_name == '菜单' and area_name in ('底部列表', '底部-更多'):
            box = Rect(90, 924, 1740, 1060)
        elif screen_name == '快捷手册' and area_name == '活跃度奖励-4':
            box = Rect(1532, 244, 1650, 350)
        elif screen_name == '快捷手册' and area_name == '今日最大活跃度':
            box = Rect(357, 223, 657, 322)
        elif screen_name in ('大世界', '大世界-普通') and area_name == '星期':
            box = Rect(195, 32, 402, 102)
        else:
            return area
        local = copy(area)
        local.pc_rect = box
        return local


def playcover_match(
    source: MatLike, raw: MatLike, mask: MatLike | None,
    center: tuple[int, int], threshold: float = 0.9, *, scale: float = 1.25,
) -> MatchResult | None:
    """只在实测图标周围匹配，拒绝无对比度和无效得分。返回画面绝对坐标。"""
    if source.shape[:2] != (1080, 1920) or raw is None:
        return None
    height, width = (round(n * scale) for n in raw.shape[:2])
    x = center[0] - width // 2 - 12
    y = center[1] - height // 2 - 12
    if x < 0 or y < 0 or x + width + 24 > 1920 or y + height + 24 > 1080:
        return None
    roi = source[y:y + height + 24, x:x + width + 24]
    if float(roi.std()) < 5:
        return None
    template = cv2.resize(raw, (width, height))
    if mask is not None:
        mask = cv2.resize(mask, (width, height), interpolation=cv2.INTER_NEAREST)
    scores = cv2.matchTemplate(roi, template, cv2.TM_CCOEFF_NORMED, mask=mask)
    scores[~np.isfinite(scores) | (scores > 1.001)] = -1
    _, best, _, pos = cv2.minMaxLoc(scores)
    if best < max(0.9, threshold):
        return None
    return MatchResult(best, x + pos[0], y + pos[1], width, height, template_scale=scale)


class PlayCoverMatcher(TemplateMatcher):
    """优先保留原始匹配。仅在已核对过的图标未命中时尝试 PlayCover 布局。"""

    def crop_and_match_template(
        self, source: MatLike, rect: Rect, template_sub_dir: str, template_id: str,
        **kwargs: object,
    ) -> MatchResultList:
        result = super().crop_and_match_template(source, rect, template_sub_dir, template_id, **kwargs)
        center = ICON_CENTERS.get((template_sub_dir, template_id))
        if result.max is not None or center is None or kwargs.get('mask') is not None:
            return result
        if kwargs.get('template_type', 'raw') != 'raw' or not kwargs.get('only_best', True):
            return result
        template = self.template_loader.get_template(template_sub_dir, template_id)
        if template is None:
            return result
        scale = ICON_SCALES.get((template_sub_dir, template_id), 1.25)
        match = playcover_match(
            source, template.raw, template.mask, center,
            float(kwargs.get('threshold', 0.9)), scale=scale,
        )
        if match is not None:
            # 上层会加回原搜索区域的左上角，必须保持该接口的相对坐标约定。
            match.x -= rect.x1
            match.y -= rect.y1
            result.append(match)
        return result

