"""PlayCover 键鼠模式下手册和街区的共用识别与窗口检查。"""
from pathlib import Path

import ApplicationServices as ax
import Quartz
from AppKit import NSRunningApplication
from cv2.typing import MatLike

from one_dragon.base.geometry.point import Point
from one_dragon.base.screen.screen_utils import (
    find_template_coord_in_area,
    is_target_screen,
)
from zzz_od.context.zzz_context import ZContext
from zzz_od.controller.playcover_control import can_control


class KeyboardScreens:
    ctx: ZContext

    @property
    def view(self) -> ZContext:
        return self.ctx

    def page(self, image: MatLike | None) -> str:
        if image is None:
            return ''
        labels = [
            label
            for label in ('大世界-普通', '菜单')
            if is_target_screen(self.view, image, screen_name=label)
        ]
        if len(labels) != 1:
            return ''
        # 识别标题图标后再看另一处文字，避免菜单动画和弹窗遮挡时误点。
        if labels[0] == '菜单':
            text = ''.join(self.ctx.ocr.run_ocr(image[925:1062, 86:1730])).replace(
                ' ', ''
            )
            return (
                '菜单'
                if sum(
                    name in text for name in ('邮件', '设置', '绳网', '仓库', '代理人')
                )
                >= 3
                else ''
            )
        # 星期会滚动消失。键鼠布局的三个常驻图标必须同时出现。
        for name in ('功能导览', '预备编队', '快捷手册'):
            icon = find_template_coord_in_area(self.view, image, '大世界-普通', name)
            if not icon or icon.confidence < 0.88:
                return ''
        return labels[0]

    def available(self, pos: Point) -> bool:
        session = Quartz.CGSessionCopyCurrentDictionary()
        if (
            not session
            or session.get('CGSSessionScreenIsLocked')
            or not self.ctx.run_context.is_context_running
        ):
            return False
        if getattr(self.ctx.controller, 'has_private_input', False) is True:
            # 后台坐标以游戏内容左上角为原点。真实鼠标所在位置不参与判断。
            return bool(pos and 0 <= pos.x < 1920 and 0 <= pos.y < 1080 and can_control(self.ctx))
        window = self.ctx.controller.game_win
        if (
            not window.is_win_valid
            or not window.is_win_active
            or window.get_win().title != '绝区零'
        ):
            return False
        owner = window.get_win().owner_pid
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(owner)
        expected = (
            Path.home()
            / 'Library/Containers/io.playcover.PlayCover/Applications/com.miHoYo.Nap.app'
        )
        if (
            not app
            or app.bundleIdentifier() != 'com.miHoYo.Nap'
            or Path(str(app.bundleURL().path())) != expected
        ):
            return False
        target = window.game2win_pos(pos)
        if not target:
            return False
        err, node = ax.AXUIElementCopyElementAtPosition(
            ax.AXUIElementCreateSystemWide(), target.x, target.y, None
        )
        return err == 0 and ax.AXUIElementGetPid(node, None) == (0, owner)

    def tabs_ready(self, image: MatLike | None) -> bool:
        """同时确认标签顺序与右侧关闭标记，忽略其他弹窗。"""
        if image is None or image.shape[:2] != (1080, 1920):
            return False
        tabs = self.ctx.ocr.run_ocr(image[108:219, 650:1740])
        for idx, name in enumerate(('目标', '日常', '训练', '作战', '战术')):
            if name not in tabs or tabs[name].max is None:
                return False
            point = tabs[name].max.center
            if abs(point.x + 650 - (799 + 187 * idx)) > 27 or abs(point.y - 72) > 18:
                return False
        close = image[243:285, 1725:1787, :3].astype('int16')
        red, green, blue = close.transpose(2, 0, 1)
        return bool(((red > 88) & (red > green * 2) & (red > blue * 3)).mean() > 0.25)
