"""PlayCover 键鼠布局下，战斗与输入通道检查。"""
from __future__ import annotations

import sys
import time
from typing import TYPE_CHECKING

from one_dragon.utils.log_utils import log
from zzz_od.controller.playcover_control import can_control

if TYPE_CHECKING:
    from collections.abc import Callable

    from cv2.typing import MatLike

    from zzz_od.context.zzz_context import ZContext


# 布局与操作系统分开。默认采用键鼠布局，保留旧触屏适配。
PLAYCOVER_LAYOUT = 'keyboard' if sys.platform == 'darwin' else None
KEYBOARD = PLAYCOVER_LAYOUT == 'keyboard'
TOUCH = PLAYCOVER_LAYOUT == 'touch'


def active(ctx: ZContext) -> bool:
    if not ctx.run_context.is_context_running or not can_control(ctx):
        return False
    if sys.platform == 'darwin':
        import Quartz
        session = Quartz.CGSessionCopyCurrentDictionary()
        if not session or session.get('CGSSessionScreenIsLocked'):
            return False
    return True


def press(ctx: ZContext, key: str, delay: float = 1.5) -> None:
    if not active(ctx):
        raise ValueError('游戏输入不可用，已停止按键')
    ctx.controller.btn_press(key, press_time=0.16)
    time.sleep(delay)


class NativeBattle:
    """调用原生识别和自动战斗。调用方负责战前条件、结算或导航。"""

    def __init__(self, ctx: ZContext, name: str | None = None):
        self.ctx = ctx
        self.bc = ctx.auto_battle_context
        self.name = name or ctx.battle_assistant_config.auto_battle_config
        self.bc.init_auto_op(sub_dir='auto_battle', op_name=self.name)

    def run(
        self, frame: Callable[[], MatLike | None], *,
        finished: Callable[[MatLike], bool] | None = None,
        danger: Callable[[MatLike], bool] | None = None,
        seconds: float = 180,
    ) -> str:
        if (finished is None) == (danger is None):
            raise ValueError('须指定一个战斗退出条件')
        start = last_hud = last_enemy = time.monotonic()
        seen = 0
        running = False
        try:
            while time.monotonic() - start < seconds:
                if not active(self.ctx):
                    raise ValueError('战斗已停止或失焦')
                im = frame()
                now = time.monotonic()
                hud = im is not None and self.bc.is_normal_attack_btn_available(im)
                if not hud:
                    seen = 0
                    if running:
                        self.bc.stop_auto_battle()
                        running = False
                    if danger is not None:
                        return '离开战斗画面'
                    if im is not None and finished(im):
                        return '已结算'
                    if now - last_hud > 22:
                        raise ValueError('未确认战斗或结算，保留本场记录')
                    time.sleep(0.12)
                    continue
                seen += 1
                last_hud = now
                if danger is not None:
                    if danger(im):
                        last_enemy = now
                    elif now - last_enemy >= 1.1:
                        return '敌人消失'
                if seen >= 2:
                    if not running:
                        if not active(self.ctx):
                            raise ValueError('启动战斗前失焦')
                        running = True
                        self.bc.start_auto_battle()
                        self.bc.auto_ultimate_enabled = self.ctx.battle_assistant_config.auto_ultimate_enabled
                        log.info('PlayCover 启动原生战斗 %s', self.name)
                    self.bc.check_battle_state(im, time.time())
                time.sleep(0.035)
            if danger is not None:
                return '接敌限时结束'
            raise ValueError('战斗超时，未确认结算')
        finally:
            if running:
                self.bc.stop_auto_battle()
