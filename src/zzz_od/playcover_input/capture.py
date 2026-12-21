"""按进程和窗口编号截图。不会读取整个桌面。"""

from __future__ import annotations

from types import SimpleNamespace

import cv2
import numpy as np
import Quartz as Q

from one_dragon.base.controller.pc_screenshot.pil_screencapper import PilScreencapper


def windows(pid: int, wid: int = 0) -> dict[int, tuple[int, int]]:
    option = (
        Q.kCGWindowListOptionIncludingWindow
        if wid
        else Q.kCGWindowListOptionOnScreenOnly
    )
    result = {}
    for record in Q.CGWindowListCopyWindowInfo(option, wid) or []:
        if (
            int(record[Q.kCGWindowOwnerPID]) != pid
            or int(record[Q.kCGWindowLayer]) != 0
        ):
            continue
        if (
            not record.get(Q.kCGWindowIsOnscreen, False)
            or float(record.get(Q.kCGWindowAlpha, 0)) < 0.9
        ):
            continue
        size = record[Q.kCGWindowBounds]
        w, h = int(size['Width']), int(size['Height'])
        if w >= 480 and h >= 270 and abs(h - w * 9 / 16) <= 72:
            result[int(record[Q.kCGWindowNumber])] = (w, h)
    return result


class QuartzCapture:
    def __init__(self, wid: int) -> None:
        self.cap = PilScreencapper(SimpleNamespace(get_hwnd=lambda: wid), 1920, 1080)

    def read(self) -> np.ndarray | None:
        img = self.cap.capture(None)
        return None if img is None else cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

    def close(self) -> None:
        self.cap.cleanup()


def normalise(img: np.ndarray | None) -> np.ndarray:
    if img is None or img.ndim != 3 or img.shape[2] != 3:
        raise RuntimeError('单窗口没有画面')
    h, w = img.shape[:2]
    if w < 480 or abs(w / h - 16 / 9) > 0.04:
        raise RuntimeError(f'单窗口内容比例异常 {w}x{h}')
    if (w, h) == (1920, 1080):
        return img
    return cv2.resize(
        img,
        (1920, 1080),
        interpolation=cv2.INTER_AREA if w > 1920 else cv2.INTER_LINEAR,
    )
