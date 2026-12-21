"""PlayCover 触屏布局的日常交互。沿用各应用的传送、配置和运行记录。"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, ClassVar

from one_dragon.base.geometry.point import Point
from one_dragon.base.operation.operation_node import operation_node
from one_dragon.utils.log_utils import log
from zzz_od.controller.playcover_control import can_control
from zzz_od.operation.zzz_operation import ZOperation

if TYPE_CHECKING:
    from cv2.typing import MatLike

    from one_dragon.base.operation.operation_round_result import OperationRoundResult
    from zzz_od.context.zzz_context import ZContext


class PlayCoverDaily(ZOperation):
    """每次只执行当前截图已确认的一步，下一步必须使用新帧。"""

    COMPLETE: ClassVar[str] = '触屏操作已确认'
    TARGETS: ClassVar[dict[str, tuple[str, ...]]] = {
        'coffee': ('咖啡店', '汀曼大师'),
        'random_play': ('18号', '十八号', '18號', '18号店员'),
        'hou_hou_bakery': ('吼吼先生', '吼吼饼铺'),
    }

    def __init__(self, ctx: ZContext, shop: str) -> None:
        super().__init__(
            ctx,
            op_name=f'PlayCover {shop}',
            timeout_seconds=100,
            need_check_game_win=False,
        )
        self.shop: str = shop
        self.handle_init()

    def handle_init(self) -> None:
        self.tried: dict[str, int] = {}
        self.blank: int = 0
        self.previous: str = ''
        self.stable: int = 0
        self.fund_level: bool = False
        self.ordered: bool = False
        self.video_selected: bool = False
        self.video_rec: bool = False
        self.opened: bool = False
        self.location_ok: bool = False

    def visible(
        self, text: str, x1: int = 0, y1: int = 0, x2: int = 1920, y2: int = 1080
    ) -> bool:
        return any(
            text in k and x1 <= x <= x2 and y1 <= y <= y2 for k, x, y in self.labels
        )

    def read(self, image: MatLike) -> None:
        self.labels: list[tuple[str, int, int]] = []
        for raw, items in self.ctx.ocr.run_ocr(image).items():
            # 汀曼特调同时出现在菜单与详情，必须保留两处位置。
            for item in items:
                pt = item.center
                self.labels.append((raw.replace(' ', ''), int(pt.x), int(pt.y)))

    def choose(self) -> str:
        """从已识别的标题、正文和按钮判断子画面。空字符串只等待。"""
        has = self.visible
        if (
            has('是否购买')
            or has('确认购买')
            or has('支付')
            or has('充值')
            or has('消耗菲林')
            or has('兑换确认')
            or has('确定购买')
        ):
            return '禁止交易'
        if self.shop != 'city_fund' and has('购买'):
            return '禁止交易'
        if self.shop == 'engagement_reward':
            return self.daily_reward()
        if self.shop == 'city_fund':
            return self.fund()
        if self.shop == 'coffee':
            if (
                has('获得', 750, 303, 1180, 476)
                and has('电量', 750, 540, 1180, 720)
                and has('确认', 828, 714, 1120, 836)
            ):
                return '电量确认'
            if self.ordered and has('跳过', 1500, 20, 1870, 200):
                return ''  # 等待自然播放，避免触及 PlayCover 窗口边缘。
            if (has('今日已') and (has('点单') or has('咖啡'))) or (
                has('不可贪杯') and has('确认')
            ):
                return '已喝咖啡'
            if has('点单', 1590, 880, 1919, 1050) and has(
                '每日免费', 1210, 880, 1630, 1050
            ):
                if self.ordered:
                    return ''
                if has('汀曼特调', 1230, 377, 1770, 649) and (
                    has('+80', 1300, 445, 1680, 663) or has('+60', 1300, 445, 1680, 663)
                ):
                    return '免费点单'
                if has('汀曼特调', 0, 897, 360, 1050):
                    return '选汀曼特调'
        if self.shop == 'hou_hou_bakery':
            if (
                self.tried.get('打开盲盒')
                and not self.tried.get('确认饼铺奖励')
                and has('获得', 820, 340, 1100, 438)
                and any(has(item, 820, 620, 1100, 688) for item in ('菲林', '丁尼'))
                and has('确认', 829, 719, 1104, 834)
            ):
                return '确认饼铺奖励'
            if has('同类型奖励') or has('相同类型的奖励'):
                return '已签到'
            if (
                has('确定', 820, 826, 1100, 1004) or has('确认', 820, 826, 1100, 1004)
            ) and (has('分享') or has('Roarin')):
                return '领取卡片'
            if has('查看今天') or (
                has('Roarin', 620, 239, 1250, 746)
                and self.tried.get('选择盲盒')
                and not has('分享')
            ):
                return '打开盲盒'
            if has('每日可领取一次') and (has('卡片兑换') or has('零食盲盒')):
                return '选择盲盒'
        if self.shop == 'random_play':
            if (
                self.tried.get('校正柜台视角')
                and has('大师模式', 0, 0, 500, 145)
                and has('景深虚化')
            ):
                return '退出相机'
            if has('昨日账本', 280, 56, 818, 288) and has('昨日总'):
                return '关昨日账本'
            if has('准备营业') and has('确认', 1000, 575, 1370, 734) and has('取消'):
                return '确认营业' if self.tried.get('开始营业') else ''
            if (
                has('开店大吉')
                or (
                    self.tried.get('确认营业')
                    and any(
                        has(left, 682, 460, 1240, 575)
                        and has(right, 682, 460, 1240, 575)
                        for left, right in (
                            ('诚信经营', '丁尼为本'),
                            ('丁尼广进', '生意兴隆'),
                        )
                    )
                )
            ) and has('确认', 812, 580, 1117, 734):
                return '营业成功'
            if has('选择宣传员', 0, 882, 641, 1051) and has(
                '确定', 1450, 931, 1840, 1071
            ):
                return '确定宣传员'
            if has('推荐上架', 1030, 920, 1530, 1071) and has('上架筛选'):
                return '推荐上架'
            if has('经营状况', 1020, 0, 1480, 120):
                if has('正在营业') or has('营业中'):
                    return '已营业'
                if has('开始营业', 1460, 875, 1859, 1065):
                    if has('选择宣传员', 623, 434, 1099, 741):
                        return '进入宣传员'
                    if has('额外奖励') or self.video_selected:
                        if not self.video_rec:
                            return '录像带入口'
                        if has('留言信息') and has('额外奖励'):
                            return '开始营业'
        if self.shop in self.TARGETS and has('星期', 130, 0, 460, 145):
            if self.opened:
                return '完成'
            if self.shop == 'random_play':
                return self.counter()
            if any(has(label, 540, 0, 1580, 538) for label in self.TARGETS[self.shop]):
                return (
                    '靠近柜台'
                    if not self.location_ok and self.shop != 'hou_hou_bakery'
                    else '交互'
                )
        return ''

    def counter(self) -> str:
        # 仅当 18 号头顶出现选中箭头才交互，避免误选招财布或信赖事件。
        im = self.last_screenshot
        if im is None:
            return ''
        for name, x, y in self.labels:
            if name not in self.TARGETS['random_play'] or not (
                365 < x < 1550 and 75 < y < 485
            ):
                continue
            if self.ctx.tm.match_template(
                im[y - 30 : y + 30, x - 90 : x - 13],
                'playcover',
                'selected_18',
                threshold=0.77,
            ).max:
                return '交互'
            if (
                1170 <= x <= 1450
                and not self.location_ok
                and not self.tried.get('侧向靠近柜台')
            ):
                return '靠近柜台'
            return ''
        if self.location_ok:
            return ''
        # 柜台落点可能面向货架。每个站位只允许一次短移。
        if (
            self.tried.get('退出相机')
            and not self.tried.get('从员工门靠近柜台')
            and self.visible('06号', 477, 257, 811, 562)
            and self.ctx.tm.match_template(
                im[216:574, 443:854], 'playcover', 'counter_staff', threshold=0.88
            ).max
        ):
            return '从员工门靠近柜台'
        if not self.tried.get('侧向靠近柜台'):
            if self.ctx.tm.match_template(
                im[249:462, 510:851], 'playcover', 'counter_shelf', threshold=0.88
            ).max or self.ctx.tm.match_template(
                im[240:614, 214:756], 'playcover', 'counter_blue', threshold=0.88
            ).max:
                return '侧向靠近柜台'
        elif not self.tried.get('校正柜台视角') and self.ctx.tm.match_template(
            im[359:722, 1255:1760], 'playcover', 'counter_radio', threshold=0.88
        ).max:
            return '校正柜台视角'
        elif not self.tried.get('校正柜台视角') and self.visible(
            '06号', 1460, 120, 1880, 428
        ):
            if self.ctx.tm.match_template(
                im[210:511, 338:801], 'playcover', 'counter_near', threshold=0.82
            ).max:
                return '校正柜台视角'
        return ''

    def daily_reward(self) -> str:
        has = self.visible
        if (
            has('获得', 746, 294, 1190, 481)
            and has('确认', 826, 709, 1104, 840)
            and (has('菲林') or has('绳网信用') or has('丁尼'))
        ):
            return '确认活跃奖励'
        if not (
            has('日常', 854, 75, 1098, 235)
            and has('今日最大活跃度', 273, 195, 745, 369)
        ):
            return ''
        matched = 0
        for x in (736, 1027, 1318, 1608):
            slot = self.last_screenshot[249:318, x - 39 : x + 39]
            hit = self.ctx.tm.match_template(
                slot, 'compendium', 'completed', threshold=0.77
            ).max
            if (
                hit is not None
                and abs(hit.center.x - 39) <= 6
                and abs(hit.center.y - 34) <= 6
            ):
                matched += 1
        if matched == 4:
            return '完成'
        return '领取活跃奖励' if self.tried.get('确认活跃奖励', 0) == 0 else ''

    def fund(self) -> str:
        has = self.visible
        if has('获得', 700, 300, 1200, 485) and has('确认', 800, 710, 1120, 829):
            return '城募奖励确认'
        on_tabs = has('成长任务', 1190, 0, 1615, 124) and has(
            '等级回馈', 907, 0, 1330, 124
        )
        if (
            not on_tabs
            and (has('成长计划') or has('城募计划') or has('典藏计划'))
            and (has('UPGRADE') or has('已购买') or has('购买') or has('立刻升级'))
        ):
            return '关闭付费介绍'
        if not on_tabs:
            return ''
        if has('今日任务') and has('本周任务'):
            if self.fund_level:
                return '等级回馈'
            if has('全部领取', 1440, 935, 1899, 1078) and any(
                k == '领取' and x > 1480 and 212 < y < 919 for k, x, y in self.labels
            ):
                return '领取任务'
            if has('已领取') and not any(
                k == '领取' and x > 1480 and 212 < y < 919 for k, x, y in self.labels
            ):
                return '等级回馈'
            return ''
        if not self.fund_level:
            return '成长任务'
        if has('全部领取', 960, 919, 1430, 1078):
            return '领取等级'
        if has('计划升级', 1320, 880, 1890, 1080) and (
            has('购买等级') or has('基础方案') or has('FREE')
        ):
            return '完成'
        return ''

    def joystick(self, side: bool = False) -> bool:
        """使用屏幕摇杆短推，按住期间不重复定位鼠标。"""
        ctl = self.ctx.controller
        if getattr(ctl, 'has_private_input', False) is True:
            if not self.ctx.run_context.is_context_running or not can_control(self.ctx):
                return False
            target = Point(600, 748) if side else Point(527 if self.shop == 'random_play' else 435, 618)
            ctl.drag_to(target, Point(435, 773), 0.42 if side else 0.62)
            return True

        import pyautogui

        window = ctl.game_win
        start = window.game2win_pos(Point(435, 773))
        end = window.game2win_pos(
            Point(600, 748)
            if side
            else Point(527 if self.shop == 'random_play' else 435, 618)
        )
        mouse = ctl._mac_virtual_hid_mouse
        if not (start and end and mouse and window.is_win_active):
            return False
        pyautogui.moveTo(start.x, start.y)
        mouse.nudge_cursor()
        time.sleep(0.12)
        if not window.is_win_active or not self.ctx.run_context.is_context_running:
            return False
        mouse.press()
        try:
            time.sleep(0.1)
            mouse.move_relative(end.x - start.x, end.y - start.y)
            time.sleep(0.42 if side else 0.62)
        finally:
            mouse.release()
        return True

    @operation_node(name='核对触屏日常', is_start_node=True, node_max_retry_times=16)
    def advance(self) -> OperationRoundResult:
        if (
            not self.ctx.run_context.is_context_running
            or not can_control(self.ctx)
        ):
            return self.round_fail('游戏不在前台')
        im = self.last_screenshot
        if im is None or im.shape[:2] != (1080, 1920) or im[::12, ::12].std() < 6:
            self.stable = 0
            return self.round_retry('等待加载', wait=0.6)
        self.read(im)
        action = self.choose()
        if action == '禁止交易':
            return self.round_fail('出现购买或付费提示，未操作')
        if not action:
            self.stable = 0
            self.blank += 1
            if self.blank > 22:
                return self.round_fail('未识别预期画面，停止操作')
            return self.round_wait('等待界面', wait=0.85)
        self.blank = 0
        self.stable = self.stable + 1 if action == self.previous else 1
        self.previous = action
        if self.stable < 2:
            return self.round_wait('复核' + action, wait=0.28)
        if action in ('完成', '已营业', '已喝咖啡', '已签到'):
            return self.round_success(self.COMPLETE)
        self.stable = 0
        if self.tried.get(action, 0) >= 3:
            return self.round_fail(action + '后画面未变化')
        if (
            not self.ctx.run_context.is_context_running
            or not can_control(self.ctx)
        ):
            return self.round_fail('游戏不在前台')
        self.tried[action] = self.tried.get(action, 0) + 1
        log.info('触屏日常 %s %s', self.shop, action)
        if action in ('侧向靠近柜台', '从员工门靠近柜台'):
            if not self.joystick(side=True):
                return self.round_fail('摇杆操作失败')
        elif action == '靠近柜台':
            self.location_ok = self.joystick()
            if not self.location_ok:
                return self.round_fail('摇杆操作失败')
        else:
            x, y = self.BUTTONS[action]
            if not self.ctx.controller.click(Point(x, y), press_time=0.14):
                return self.round_fail('触屏输入未送达')
        if action == '免费点单':
            self.ordered = True
        if action == '确定宣传员':
            self.video_selected = True
        if action == '推荐上架':
            self.video_rec = True
        if action == '等级回馈':
            self.fund_level = True
        if action in ('电量确认', '营业成功', '确认饼铺奖励'):
            self.opened = True
        return self.round_wait(action, wait=1.65 if action == '交互' else 1.15)

    BUTTONS: ClassVar[dict[str, tuple[int, int]]] = {
        '确认活跃奖励': (979, 778),
        '领取活跃奖励': (495, 272),
        '交互': (1525, 806),
        '校正柜台视角': (135, 943),
        '退出相机': (136, 64),
        '选汀曼特调': (158, 882),
        '免费点单': (1770, 970),
        '确认饼铺奖励': (982, 777),
        '电量确认': (975, 777),
        '选择盲盒': (1180, 500),
        '打开盲盒': (960, 540),
        '领取卡片': (961, 917),
        '关昨日账本': (1468, 155),
        '进入宣传员': (872, 767),
        '确定宣传员': (1638, 1013),
        '录像带入口': (1161, 771),
        '推荐上架': (1339, 1015),
        '开始营业': (1651, 994),
        '确认营业': (1168, 647),
        '营业成功': (965, 650),
        '关闭付费介绍': (1804, 89),
        '成长任务': (1402, 64),
        '领取任务': (1676, 1012),
        '等级回馈': (1112, 65),
        '领取等级': (1226, 1018),
        '城募奖励确认': (975, 777),
    }
