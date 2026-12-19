"""两个通知设置入口共用同一个账号的 QQ 汇总选项。"""

import sys

from qfluentwidgets import FluentIcon

from one_dragon_qt.widgets.setting_card.switch_setting_card import SwitchSettingCard


class QQRoundSettingCard(SwitchSettingCard):
    def __init__(self):
        super().__init__(
            icon=FluentIcon.MESSAGE,
            title='整轮合并推送',
            content='QQ 机器人在整轮结束后只发一条汇总。关闭后按各应用的通知设置推送。下轮生效。',
            on_text_cn='开启',
            off_text_cn='关闭',
        )
        self.setObjectName('qq_merge_round')

    def bind(self, ctx):
        supported = sys.platform == 'darwin' and ctx.current_instance_idx == 1
        self.setVisible(supported)
        if supported:
            self.init_with_adapter(ctx.notify_config.get_prop_adapter('qq_merge_round'))
