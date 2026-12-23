"""把单轮后台会话绑定到现有的 GUI 任务线程。"""

from __future__ import annotations

import fcntl
import os
import subprocess
import threading
import time
from contextlib import nullcontext
from pathlib import Path
from typing import TYPE_CHECKING

import objc

from one_dragon.base.config.one_dragon_config import InstanceRun
from one_dragon.base.operation.application import application_const
from one_dragon.base.operation.application.application_run_context import (
    ApplicationRunResult,
    RunFinishReason,
)
from one_dragon.utils.log_utils import log
from zzz_od.application.one_dragon_app.qq_report import DailyReport
from zzz_od.playcover_input.controller import PrivateZPcController
from zzz_od.playcover_input.recognition import Reader, enter_world
from zzz_od.playcover_input.runtime import Game, pump

if TYPE_CHECKING:
    from one_dragon.base.controller.controller_base import ControllerBase
    from zzz_od.context.zzz_context import ZContext

# 只允许已检查过输入路径的内置日常。未接入的玩法可显式选择前台启动。
DAILY = frozenset(
    {
        'email',
        'daily_signin',
        'random_play',
        'coffee',
        'charge_plan',
        'city_fund',
        'ridu_weekly',
        'engagement_reward',
    }
)


class DailyController:
    """保留 GUI、模型和运行记录，仅在日常执行期间替换控制器。"""

    def __init__(self, ctx: ZContext) -> None:
        self.ctx = ctx
        self.busy = threading.Lock()
        self.cancel = threading.Event()
        self.game: Game | None = None
        self.controller: PrivateZPcController | None = None
        self.original: ControllerBase | None = None
        self.holder: subprocess.Popen | None = None

    @property
    def active(self) -> bool:
        return self.busy.locked()

    def _check_task(self, app_id: str, instance_idx: int, group_id: str) -> None:
        ctx = self.ctx
        if (
            instance_idx != 1
            or ctx.current_instance_idx != 1
            or not ctx.ready_for_application
            or ctx.controller is None
        ):
            raise RuntimeError('请等待初始化完成并切到国服实例 01')
        if not ctx.run_context.is_context_stop:
            raise RuntimeError('已有应用在执行')
        if app_id in DAILY:
            return
        if (
            app_id != application_const.ONE_DRAGON_APP_ID
            or group_id != application_const.DEFAULT_GROUP_ID
        ):
            raise RuntimeError(
                '该应用未适配后台键鼠，请退出助手后使用 --foreground 启动'
            )
        config = ctx.one_dragon_config
        if config.instance_run == InstanceRun.ALL.value.value and any(
            i.idx != 1 for i in config.instance_list_in_od
        ):
            raise RuntimeError('后台模式不切换账号，请只运行实例 01')
        group = ctx.app_group_manager.get_group_config(
            instance_idx=instance_idx, group_id=group_id
        )
        enabled = {i.app_id for i in group.app_list if i.enabled} if group else set()
        if not enabled:
            raise RuntimeError('请先勾选需要运行的一条龙日常')
        unsupported = enabled - DAILY
        if unsupported:
            raise RuntimeError(
                '请先取消未适配的日常，或使用 --foreground 启动。未适配项 '
                + ', '.join(sorted(unsupported))
            )

    def permits(self, app_id: str) -> bool:
        """应用组每一步都核验实例、后台控制器和可用任务。"""
        return (
            app_id in DAILY
            and self.ctx.current_instance_idx == 1
            and self.controller is not None
            and self.ctx.controller is self.controller
            and not self.cancel.is_set()
            and self.controller.private_ready()
        )

    def _open(self) -> None:
        ctx = self.ctx
        self.holder = subprocess.Popen(
            ['/usr/bin/caffeinate', '-di', '-w', str(os.getpid())]
        )
        self.game = game = Game()
        game.cancelled = self.cancel
        game.start()
        self.original = ctx.controller
        self.controller = controller = PrivateZPcController(game, ctx.game_config)
        if not controller.init_before_context_run():
            raise RuntimeError('绝区零窗口未就绪')
        ctx.controller = controller
        reader = Reader(ctx.ocr)
        enter_world(game, reader, controller, 165)
        end = time.monotonic() + 17
        stable = 0
        while time.monotonic() < end:
            if ctx.current_instance_idx != 1 or ctx.controller is not controller:
                raise RuntimeError('实例或控制器已改变')
            image = controller.screenshot()[1]
            stable = (
                stable + 1 if game.status().flags & 8 and reader.zzz_world(image) else 0
            )
            if stable >= 2:
                log.info('后台键鼠已连接绝区零，窗口 %s，进程 %s', game.wid, game.pid)
                return
            pump(0.32)
        raise RuntimeError('未核实绝区零街区，停止本轮')

    def interrupt_background(self) -> bool:
        """启动、识别和正式执行时都允许停止。由工作线程最终释放连接。"""
        if not self.active:
            return False
        self.cancel.set()
        if self.game is not None:
            self.game.suspended = True
        if not self.ctx.run_context.is_context_stop:
            self.ctx.run_context.stop_running()
        return True

    def poll(self) -> None:
        """由主窗口检查接管与断流，不在界面线程等待游戏。"""
        game = self.game
        if (
            game is not None
            and self.active
            and not self.cancel.is_set()
            and not game.stop.is_set()
        ):
            if (
                game.suspended
                or self.ctx.current_instance_idx != 1
                or (game.verified and game.ch.peer is None)
            ):
                self.interrupt_background()

    def _close(self) -> None:
        try:
            try:
                if (
                    self.controller is not None
                    and self.ctx.controller is self.controller
                    and self.game is not None
                    and self.game.ch.peer is not None
                ):
                    # 断连后插件已松键，重复发送可能掩盖最初的错误。
                    self.ctx.auto_battle_context.stop_auto_battle()
            finally:
                if self.game is not None:
                    self.game.close()
        finally:
            if self.original is not None and self.ctx.controller is self.controller:
                self.ctx.controller = self.original
            try:
                if self.holder is not None:
                    self.holder.terminate()
                    self.holder.wait(timeout=4)
            finally:
                self.game = self.original = self.controller = self.holder = None

    def run_gui(
        self, app_id: str, instance_idx: int, group_id: str
    ) -> ApplicationRunResult:
        """所有后台日常走一条龙原生任务和记录；同款只允许一个启动者。"""
        result = ApplicationRunResult(
            RunFinishReason.NOT_STARTED, app_id, instance_idx, group_id
        )
        if not self.busy.acquire(blocking=False):
            log.error('已有一轮后台日常正在运行')
            return result
        self.cancel.clear()
        self.ctx.playcover_input_reserved = True
        try:
            self._check_task(app_id, instance_idx, group_id)
            lock = Path.home() / 'Library/Caches/OneDragon-PlayCover/daily.lock'
            lock.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with objc.autorelease_pool(), lock.open('a') as handle:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                # 整轮在启动前收集月卡回执，退出确认后再推送。单独启动应用沿用原设置。
                full = app_id == application_const.ONE_DRAGON_APP_ID
                with DailyReport('一条龙', ctx=self.ctx) if full else nullcontext() as report:
                    try:
                        log.info('正在启动后台绝区零，加载期间可按停止')
                        self._open()
                        if report is not None:
                            report.launched = True
                        self._check_task(app_id, instance_idx, group_id)
                        self.game.guard()
                        result = self.ctx.run_context.run_application(
                            app_id, instance_idx, group_id
                        )
                        if self.cancel.is_set():
                            result = ApplicationRunResult(
                                RunFinishReason.STOPPED, app_id, instance_idx, group_id
                            )
                    finally:
                        self._close()
                        if report is not None and report.launched:
                            report.closed = True
                    if report is not None:
                        report.complete = result.finish_reason == RunFinishReason.COMPLETED
        except Exception as exc:
            log.error('本轮绝区零后台任务停止 %s', exc, exc_info=True)
            if result.finish_reason == RunFinishReason.COMPLETED:
                result = ApplicationRunResult(
                    RunFinishReason.FAILED, app_id, instance_idx, group_id
                )
        finally:
            self.ctx.playcover_input_reserved = False
            self.busy.release()
        return result
