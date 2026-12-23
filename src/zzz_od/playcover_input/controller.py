"""一条龙使用的后台控制器。保留原有动作映射和截图、UID 遮盖逻辑。"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Never

import cv2
import numpy as np

from one_dragon.base.controller.controller_base import ControllerBase
from one_dragon.base.controller.drag_timing import DragTiming
from one_dragon.base.controller.pc_button.pc_button_controller import PcButtonController
from one_dragon.base.geometry.point import Point
from one_dragon.utils import os_utils
from zzz_od.config.game_config import GameConfig
from zzz_od.context.playcover_screen import ICON_CENTERS, playcover_match
from zzz_od.controller.zzz_pc_controller import ZPcController
from zzz_od.playcover_input.audio import PrivateAudio
from zzz_od.playcover_input.runtime import Game, pump


class BoundWindow:
    def __init__(self, game: Game) -> None:
        self.game = game
        self.win_title = '绝区零'

    @property
    def is_win_valid(self) -> bool:
        self.game.guard()
        return True

    @property
    def is_win_active(self) -> bool:
        self.game.guard()
        return False

    def get_hwnd(self) -> int:
        self.game.guard()
        return self.game.wid

    def init_win(self) -> None:
        self.game.guard()

    refresh_win = active = init_win

    def update_win_title(self, title: str) -> None:
        if title != '绝区零':
            raise ValueError('只允许绑定本次启动的绝区零')


class PrivateButtons(PcButtonController):
    def __init__(self, game: Game) -> None:
        super().__init__()
        self.game = game

    def change(self, key: str, down: bool) -> None:
        if key.startswith('mouse_'):
            self.game.button(key[6:], down)
        else:
            self.game.press(key, down)

    def tap(self, key: str) -> None:
        self.press(key, 0.13)

    def press(self, key: str, press_time: float | None = None) -> None:
        self.change(key, True)
        if press_time is not None:
            try:
                pump(max(float(press_time), 0.055))
            finally:
                self.release(key)

    def release(self, key: str) -> None:
        # 暂停回调可能晚于会话关闭。沿用输入和通道的加锁顺序，
        # 与关闭操作串行，停止后的松键由 Game.close 统一处理。
        with self.game.intent, self.game.ch.lock:
            if self.game.stop.is_set():
                return
            self.change(key, False)

    def reset(self) -> None:
        self.game.reset()


class PrivateZPcController(ZPcController):
    """只接受独立游戏通道，保留 ZPcController 的战斗按键和转向接口。"""

    def __init__(self, game: Game, config: GameConfig) -> None:
        if game.name != 'zzz':
            raise ValueError('输入目标不是绝区零')
        ControllerBase.__init__(self)
        self.local = game
        self._mac_virtual_hid_mouse = None
        self.has_private_input = True
        self.game_win = BoundWindow(game)
        self.screenshot_method = 'PlayCover 绑定窗口'
        self.standard_width, self.standard_height = 1920, 1080
        self.keyboard_controller = self.btn_controller = PrivateButtons(game)
        self.is_moving = False
        self.game_config = config
        self.action_keys = config.get_action_keys()

    def private_audio_stream(self) -> PrivateAudio:
        return PrivateAudio(self.local)

    def private_ready(self) -> bool:
        self.local.guard()
        return self.local.ch.peer is not None

    def sync_game_config(self, game_config: GameConfig) -> None:
        if game_config is not self.game_config:
            self.local.suspended = True
            raise RuntimeError('实例配置发生变化，已停止本轮')

    def init_game_win(self) -> bool:
        return self.is_game_window_ready

    def init_before_context_run(self) -> bool:
        return self.init_game_win()

    def enable_foreground_mode(self) -> None:
        self.local.guard()
        self.enable_keyboard()

    def cleanup_after_app_shutdown(self) -> None:
        self.local.suspended = True
        if self.local.ch.peer:
            self.btn_controller.reset()

    def active_window(self) -> None:
        self.local.guard()

    def close_game(self) -> None:
        raise RuntimeError('由本轮会话核验归属后关闭游戏')

    def _get_mac_virtual_hid_mouse(self) -> Never:
        raise RuntimeError('独立输入禁止调用系统鼠标服务')

    def input_str(self, to_input: str, interval: float = 0.1) -> None:
        raise RuntimeError('不允许自动输入账号、验证码或剪贴板内容')

    def get_screenshot(self, independent: bool = False) -> np.ndarray:
        return cv2.cvtColor(self.local.shot(), cv2.COLOR_BGR2RGB)

    def btn_tap(self, key: str) -> None:
        self.btn_controller.tap(key)

    def btn_press(self, key: str, press_time: float | None = None) -> None:
        self.btn_controller.press(key, press_time)

    def btn_release(self, key: str) -> None:
        self.btn_controller.release(key)

    def mouse_move(self, game_pos: Point) -> None:
        self.local.move(game_pos.x, game_pos.y)

    def move_mouse_relative(self, dx: float, dy: float) -> None:
        self.local.delta(round(dx), round(dy))

    def _current(self) -> Point:
        state = self.local.status()
        if state.x < 0 or state.y < 0:
            raise RuntimeError('游戏内尚无已确认的光标位置')
        return Point(state.x, state.y)

    @contextmanager
    def _alt(self, enabled: bool) -> Iterator[None]:
        if enabled:
            self.btn_press('alt')
        try:
            if enabled:
                pump(0.16)
            yield
        finally:
            if enabled:
                self.btn_release('alt')

    def click(
        self, pos: Point | None = None, press_time: float = 0.1, pc_alt: bool = False
    ) -> bool:
        pos = self._current() if pos is None else pos
        if not (0 <= pos.x < 1920 and 0 <= pos.y < 1080):
            return False
        with self.local.intent, self._alt(pc_alt):
            self.local.click(pos.x, pos.y, duration=max(press_time, 0.075))
        return True

    _foreground_click = click

    def drag_to(
        self,
        end: Point,
        start: Point | None = None,
        duration: float = 0.5,
        *,
        timing: DragTiming | None = None,
    ) -> None:
        start = self._current() if start is None else start
        self.local.drag(
            start.x,
            start.y,
            end.x,
            end.y,
            timing.move_duration if timing else duration,
            timing.press_wait if timing else 0.08,
            timing.release_wait if timing else 0.08,
        )

    def _foreground_drag(
        self,
        start: Point,
        end: Point,
        duration: float = 0.5,
        *,
        timing: DragTiming | None = None,
    ) -> None:
        self.drag_to(end, start, duration, timing=timing)

    def scroll(self, down: int, pos: Point | None = None) -> None:
        with self.local.intent:
            if pos is not None:
                self.mouse_move(pos)
                pump(0.08)
            self.local.scroll(-int(down) * 10)

    @staticmethod
    def world_icons(rgb: np.ndarray) -> bool:
        """复用正式 PlayCover 模板，不根据窗口标题猜测游戏内状态。"""
        for name in ('function_menu', 'preset_config'):
            folder = (
                Path(os_utils.get_work_dir()) / 'assets/template/normal_world' / name
            )
            raw = cv2.imread(str(folder / 'raw.png'))
            mask = cv2.imread(str(folder / 'mask.png'), cv2.IMREAD_GRAYSCALE)
            if raw is None or mask is None:
                raise RuntimeError('一条龙原有模板缺失')
            if (
                playcover_match(
                    rgb,
                    cv2.cvtColor(raw, cv2.COLOR_BGR2RGB),
                    mask,
                    ICON_CENTERS['normal_world', name],
                )
                is None
            ):
                return False
        return True
