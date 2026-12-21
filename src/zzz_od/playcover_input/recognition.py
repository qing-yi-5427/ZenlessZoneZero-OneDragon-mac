"""复用一条龙本机 OCR，在预期位置识别登录入口、主界面，不处理额外确认。"""

from __future__ import annotations

import time

import cv2
import numpy as np

from one_dragon.base.geometry.point import Point
from one_dragon.base.matcher.ocr.onnx_ocr_matcher import OnnxOcrMatcher
from zzz_od.playcover_input.controller import PrivateZPcController
from zzz_od.playcover_input.runtime import Game, emit, pump


class Reader:
    """复用当前一条龙已经加载的识别模型。"""

    def __init__(self, ocr: OnnxOcrMatcher) -> None:
        self.ocr = ocr

    def texts(
        self,
        rgb: np.ndarray,
        box: tuple[int, int, int, int] | None = None,
        zoom: float = 1,
    ) -> list[str]:
        if box:
            x0, y0, x1, y1 = box
            rgb = rgb[y0:y1, x0:x1]
        if zoom != 1:
            rgb = cv2.resize(rgb, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_CUBIC)
        return [
            word.replace(' ', '').replace('／', '/')
            for word in self.ocr.run_ocr(rgb, threshold=0.50)
        ]

    @staticmethod
    def safe(words: list[str]) -> None:
        text = ''.join(words)
        if any(
            k in text
            for k in (
                '确认',
                '取消',
                '购买',
                '充值',
                '支付',
                '重试',
                '下载',
                '更新通知',
                '解压',
                '校验中',
                '选择账号',
                '重新登录',
                '验证码',
                '手机号',
                '实名',
                '账号登录',
                '扫码登录',
                '安全验证',
                '用户协议',
                '领取',
                '已断开',
                '重新连接',
                '使用菲林',
                '系统错误',
                '密码登录',
                '点击空白',
                '点击继续',
            )
        ):
            raise RuntimeError('识别到额外弹窗或登录确认，已停止，未点击')

    def title(self, rgb: np.ndarray) -> bool:
        text = ''.join(self.texts(rgb, (756, 823, 1163, 946), 1.8))
        if '点击进入游戏' not in text:
            return False
        label = self.texts(rgb, (1650, 15, 1900, 214), 1.6)
        if not any('16+' in word or '适龄' in word for word in label):
            return False
        self.safe(self.texts(rgb, (0, 0, 1920, 1040)))
        return True

    def zzz_world(self, rgb: np.ndarray) -> bool:
        for box, factor in (((120, 10, 512, 152), 1.55), ((175, 12, 451, 142), 1.6)):
            left = ''.join(self.texts(rgb, box, factor)).upper()
            if '星期' in left or 'NEWERIDU' in left:
                break
        else:
            return False
        if PrivateZPcController.world_icons(rgb):
            return True
        # PC 热键布局随渲染分辨率变化。要求同一行中至少三项并明确包含 F2。
        row = set(self.texts(rgb, (1120, 55, 1840, 192), 1.7))
        return 'F2' in row and len(row & {'F1', 'F2', 'F3', 'F4'}) >= 3


def enter_world(
    game: Game, reader: Reader, ctrl: PrivateZPcController, timeout: int = 150
) -> None:
    """连续两次识别到标题页才点击一次，之后不重试。"""
    end = time.monotonic() + timeout
    confirmed = 0
    clicked = False
    activity = 0
    stage = ''
    while time.monotonic() < end:
        pump(0.45)
        game.guard()
        state = game.status()
        if state.ticks <= 0:
            continue
        try:
            rgb = ctrl.screenshot()[1]
        except RuntimeError as ex:
            if '没有画面' not in str(ex):
                raise
            confirmed = 0
            continue
        now = time.monotonic()
        if state.flags & 8:  # 大世界锁定视角，具体界面稍后由助手再次识别。
            if not reader.zzz_world(rgb):
                if stage != 'hud':
                    emit('绝区零等待主界面识别')
                stage = 'hud'
                continue
            emit(game.name, '已进入游戏，准备检查主界面')
            return
        if now - activity > 15:
            emit(game.name, '等待进入游戏' if clicked else '等待标题画面')
            activity = now
        if clicked or state.flags & 15 != 7:
            confirmed = 0
            continue
        if not reader.title(rgb):
            confirmed = 0
            continue
        confirmed += 1
        if confirmed < 2:
            continue
        check = game.status()
        if (check.flags & 15) != 7 or check.ticks <= state.ticks:
            raise RuntimeError('进入前游戏状态已变化或停止刷新')
        emit(game.name, '已两次识别到进入按钮')
        if not ctrl.click(Point(960, 888), press_time=0.14):
            raise RuntimeError('一条龙未投递点击')
        clicked = True
    raise TimeoutError(f'{game.name} 未在时限内进入可操作的主界面，未处理弹窗')
