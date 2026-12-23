"""两个通知设置入口共用同一个账号的 QQ 汇总选项。"""

import sys

from qfluentwidgets import FluentIcon

from one_dragon_qt.widgets.setting_card.switch_setting_card import SwitchSettingCard


class QQRoundSettingCard(SwitchSettingCard):
    def __init__(self):
        super().__init__(
            icon=FluentIcon.MESSAGE,
            title='整轮合并推送',
            content='整轮结束后发 QQ 汇总，开启图片时附一张结算长图。关闭合并后按各应用推送。下轮生效。',
            on_text_cn='开启',
            off_text_cn='关闭',
        )
        self.setObjectName('qq_merge_round')

    def bind(self, ctx):
        supported = sys.platform == 'darwin' and ctx.current_instance_idx == 1
        self.setVisible(supported)
        if supported:
            self.init_with_adapter(ctx.notify_config.get_prop_adapter('qq_merge_round'))
