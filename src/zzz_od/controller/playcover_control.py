"""PlayCover 活动检查。专用输入按进程和窗口判断，原有控制器继续检查前台。"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from zzz_od.context.zzz_context import ZContext


def can_control(ctx: ZContext) -> bool:
    """只允许经过本轮控制器核验的窗口接收输入。"""
    ctl = ctx.controller
    if ctl is None:
        return False
    if getattr(ctl, 'has_private_input', False) is True:
        return ctl.private_ready()
    return bool(ctl.game_win.is_win_active)
