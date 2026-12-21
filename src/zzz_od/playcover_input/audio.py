"""可选的绝区零进程声音接口。仅在战斗请求声音时打开。"""

from __future__ import annotations

import ctypes as C
from pathlib import Path

import numpy as np

from zzz_od.playcover_input.runtime import Game


class PrivateAudio:
    """只取已验证的绝区零 PID，不回退到系统混音。"""

    def __init__(self, game: Game) -> None:
        if game.name != 'zzz':
            raise ValueError('声音通道只接受已绑定的绝区零窗口')
        self.game = game
        self.lib = C.CDLL(
            str(
                Path(__file__).resolve().parents[3]
                / '.install/libod_window_audio.dylib'
            )
        )
        self.lib.od_sck_bind_game.argtypes = [C.c_int, C.c_uint32]
        self.lib.od_sck_bind_game.restype = C.c_int
        self.lib.od_sck_audio_start.argtypes = [C.c_int]
        self.lib.od_sck_audio_start.restype = C.c_int
        self.lib.od_sck_audio_read.argtypes = [C.POINTER(C.c_float), C.c_int, C.c_int]
        self.lib.od_sck_audio_read.restype = C.c_int
        self.lib.od_sck_audio_stop.argtypes = []
        self.lib.od_sck_audio_stop.restype = None
        self.lib.od_sck_audio_last_error.argtypes = []
        self.lib.od_sck_audio_last_error.restype = C.c_char_p
        self.active = False

    def start(self, sample_rate: int = 32000) -> None:
        self.game.guard()
        if self.active or self.lib.od_sck_bind_game(self.game.pid, self.game.wid):
            raise RuntimeError('声音窗口归属检查失败')
        code = self.lib.od_sck_audio_start(sample_rate)
        if code:
            err = (self.lib.od_sck_audio_last_error() or b'').decode('utf8', 'replace')
            raise RuntimeError(f'绝区零专用声音流不可用 {code} {err}')
        self.active = True

    def read(self, count: int, timeout_ms: int = 100) -> np.ndarray:
        if not self.active or not 1 <= count <= 32000:
            raise RuntimeError('绝区零专用声音流未启动或帧长度无效')
        self.game.guard()
        out = np.zeros(count, np.float32)
        n = self.lib.od_sck_audio_read(
            out.ctypes.data_as(C.POINTER(C.c_float)), count, timeout_ms
        )
        if not 0 <= n <= count:
            raise RuntimeError('专用声音流中止')
        return out[:n]

    def close(self) -> None:
        if self.active:
            self.lib.od_sck_audio_stop()
            self.active = False
