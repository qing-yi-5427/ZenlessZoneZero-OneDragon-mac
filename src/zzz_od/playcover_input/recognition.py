"""复用一条龙本机 OCR，在预期位置识别登录入口、主界面，不处理额外确认。"""

from __future__ import annotations

import re
import time

import cv2
import numpy as np

from one_dragon.base.geometry.point import Point
from one_dragon.base.matcher.ocr.onnx_ocr_matcher import OnnxOcrMatcher
from zzz_od.application.one_dragon_app.round_album import capture as save_receipt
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

    def zzz_monthly_receipt(self, rgb: np.ndarray) -> bool:
        """仅识别已有月卡的到账凭据，拒绝商店、购买和确认界面。"""
        if '今日到账' not in self.texts(rgb, (676, 276, 1070, 442), 1.6):
            return False
        detail = self.texts(rgb, (654, 470, 1145, 680), 1.6)
        if not any(re.fullmatch(r'月卡剩余[0-9]{1,3}天', t) for t in detail):
            return False
        if not any(re.fullmatch(r'[xX×]90', t) for t in detail):
            return False
        words = self.texts(rgb, (0, 0, 1920, 1040))
        self.safe(words)
        text = ''.join(words)
        return not any(
            t in text for t in ('订购', '续费', '续购', '立即购买', '消耗', '是否')
        )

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
    """加载时只识别窗口，标题稳定后再查询游戏，最多点击一次进入。"""
    end = time.monotonic() + timeout
    since = None
    clicked = False
    receipt_closed = False
    emit('zzz 等待标题画面（仅识别窗口）')
    while time.monotonic() < end:
        pump(0.55)
        game.guard()
        try:
            rgb = ctrl.screenshot()[1]
        except RuntimeError as exc:
            if '没有画面' not in str(exc):
                raise
            since = None
            continue
        if clicked:
            if not receipt_closed and reader.zzz_monthly_receipt(rgb):
                pump(0.45)
                game.guard()
                if not reader.zzz_monthly_receipt(ctrl.screenshot()[1]):
                    continue
                check = game.status()
                if check.flags & 15 != 7 or time.monotonic() >= end:
                    continue
                game.guard()
                if not ctrl.click(Point(810, 312), press_time=0.14):
                    raise RuntimeError('未投递月卡到账页关闭操作')
                save_receipt('月卡', rgb, '菲林 ×90')
                receipt_closed = True
                emit('zzz 已双帧核实月卡今日到账，关闭提示一次')
                pump(1.0)
                continue
            if reader.zzz_world(rgb) and game.status().flags & 8:
                emit('zzz 已进入游戏，准备检查主界面')
                return
            continue
        if not reader.title(rgb):
            since = None
            if reader.zzz_world(rgb) and game.status().flags & 8:
                emit('zzz 已核实直接进入街区')
                return
            continue
        now = time.monotonic()
        if since is None:
            since = now
            emit('zzz 首次识别到标题，等待加载稳定')
            continue
        if now - since < 6:
            continue
        # 同一张缓存截图不能作为游戏恢复渲染的证据。
        prior = game.status()
        pump(0.45)
        game.guard()
        if (
            prior.flags & 15 != 7
            or prior.ticks <= 0
            or not reader.title(ctrl.screenshot()[1])
        ):
            since = None
            continue
        check = game.status()
        if (
            check.flags & 15 != 7
            or check.ticks <= prior.ticks
            or time.monotonic() >= end
        ):
            since = None
            continue
        game.guard()
        emit('zzz 标题与渲染已复核，点击进入一次')
        if not ctrl.click(Point(960, 888), press_time=0.14):
            raise RuntimeError('一条龙未投递点击')
        clicked = True
    raise TimeoutError('绝区零未在时限内进入街区，未重试点击')
