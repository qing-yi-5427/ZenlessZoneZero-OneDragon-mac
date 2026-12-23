import re
import uuid
from contextvars import ContextVar
from copy import deepcopy
from typing import ClassVar

from one_dragon.base.operation.application import application_const
from one_dragon.base.operation.operation_edge import node_from
from one_dragon.base.operation.operation_node import operation_node
from one_dragon.base.operation.operation_notify import NotifyTiming, node_notify
from one_dragon.base.operation.operation_round_result import OperationRoundResult
from one_dragon.utils import cv2_utils, str_utils
from one_dragon.utils.log_utils import log
from zzz_od.application.charge_plan import charge_plan_const
from zzz_od.application.charge_plan.charge_plan_config import (
    ChargePlanConfig,
    ChargePlanItem,
    RestoreChargeEnum,
)
from zzz_od.application.charge_plan.charge_plan_run_record import ChargePlanRunRecord
from zzz_od.application.charge_plan.plan_policy import (
    next_with_remaining,
    patrol_bonus,
    rotate_material,
    validate_plan,
)
from zzz_od.application.one_dragon_app.round_album import capture as save_receipt
from zzz_od.application.zzz_application import ZApplication
from zzz_od.context.zzz_context import ZContext
from zzz_od.operation.back_to_normal_world import BackToNormalWorld
from zzz_od.operation.challenge_mission.check_next_after_battle import (
    ChooseNextOrFinishAfterBattle,
)
from zzz_od.operation.compendium.area_patrol import AreaPatrol
from zzz_od.operation.compendium.combat_simulation import CombatSimulation
from zzz_od.operation.compendium.expert_challenge import ExpertChallenge
from zzz_od.operation.compendium.notorious_hunt import NotoriousHunt
from zzz_od.operation.compendium.tp_by_compendium import TransportByCompendium
from zzz_od.operation.exchange_ether_battery import ExchangeEtherBattery

EVENING_CHARGE = ContextVar('evening_charge', default=False)


class ChargePlanApp(ZApplication):
    """体力计划:按计划消耗电量刷训练副本(实战模拟室/区域巡防/专业挑战室/恶名狩猎-深度追猎)及电量合成(合成电池),支持循环与电量不足时用储蓄电量/以太电池补体。各分类按电量消耗,无日/周次数限。"""

    STATUS_NO_PLAN: ClassVar[str] = '没有可运行的计划'
    STATUS_ROUND_FINISHED: ClassVar[str] = '已完成一轮计划'
    STATUS_FIND_NEXT_PLAN: ClassVar[str] = '继续查找下一个计划'

    def __init__(self, ctx: ZContext):
        ZApplication.__init__(
            self,
            ctx=ctx,
            app_id=charge_plan_const.APP_ID,
            op_name=charge_plan_const.APP_NAME,
        )
        self.config: ChargePlanConfig = self.ctx.run_context.get_config(
            app_id=charge_plan_const.APP_ID,
            instance_idx=self.ctx.current_instance_idx,
            group_id=application_const.DEFAULT_GROUP_ID,
        )
        self.run_record: ChargePlanRunRecord = self.ctx.run_context.get_run_record(
            app_id=charge_plan_const.APP_ID,
            instance_idx=self.ctx.current_instance_idx,
        )

        if EVENING_CHARGE.get():
            self.run_record = ChargePlanRunRecord(
                instance_idx=ctx.current_instance_idx,
                game_refresh_hour_offset=ctx.game_account_config.game_refresh_hour_offset,
                evening=True,
            )

        self.with_remaining: bool = False
        self.summary: dict = {}
        self.plan_day: str = ''
        self.signature: list[dict] = []
        self.options: tuple = ()
        self.pending_drop = False
        self.checked_stock: set[str] = set()
        self.basic_counts: dict[str, int] = {}
        self.bonus_seen: set[str] = set()
        self.goal_done = False
        self.before_runs: int = 0
        self.battery_charge: int = 0  # 电量
        self.backup_battery_charge: int = 0  # 储蓄电量
        self.ether_battery: int = 0  # 以太电池数量
        self.temp_plan: ChargePlanItem | None = None  # 本次运行临时插入的计划
        self.last_tried_plan: ChargePlanItem | None = None
        self.current_plan: ChargePlanItem | None = None
        self.double_reward_checked: bool = False  # 本次运行是否已检查过多倍活动

    @operation_node(name='开始体力计划', is_start_node=True)
    def start_charge_plan(self) -> OperationRoundResult:
        # 每轮开始清理临时计划和上轮状态，确保本轮从头选择计划
        self.temp_plan = None
        self.last_tried_plan = None
        self.double_reward_checked = False
        for plan in self.config.plan_list:
            plan.skipped = False
        current_dt = self.run_record.get_current_dt()
        if self.config.try_reset_plan_times_by_dt(current_dt):
            log.info('已按游戏刷新日重置体力计划已运行次数 %s', current_dt)
        self.options = self._options()
        self.checked_stock.clear()
        self.basic_counts.clear()
        self.bonus_seen.clear()
        self.goal_done = False
        self.pending_drop = False
        self.plan_day = current_dt
        self.signature = self.config.target_signature()
        self.summary = {'id': uuid.uuid4().hex, 'counts': {}, 'finished': False}
        self.activity_id = None
        self.run_record.update('power_summary', deepcopy(self.summary))
        try:
            validate_plan(
                self.config.plan_list, self.ctx.compendium_service,
                loop=self.config.loop, restore=self.config.restore_charge,
                scheduled=EVENING_CHARGE.get(), follow_agent=self.config.follow_agent,
            )
        except ValueError as exc:
            return self.round_fail(str(exc))
        self.with_remaining = self.config.follow_agent or any(
            p.use_remaining or p.stock_goal for p in self.config.plan_list
        )
        return self.round_success()

    def _options(self) -> tuple:
        return (
            self.config.loop, self.config.restore_charge, self.config.double_reward,
            self.config.follow_agent, self.config.target_agent, self.config.rotate_basic,
            *[deepcopy(self.config.get(key)) for key in (
                'rotation_anchor', 'combat_simulation_double_reward_config', 'area_patrol_double_reward_config'
            )],
        )

    def _same_plan(self) -> bool:
        return (
            self.plan_day == self.run_record.get_current_dt()
            and self.signature == self.config.target_signature()
            and self._options() == self.options
        )

    @node_from(from_name='挑战完成')
    @node_from(from_name='开始体力计划')
    @node_from(from_name='跳过或结束计划', status=STATUS_FIND_NEXT_PLAN)
    @operation_node(name='前往大世界')
    def back_before_open_compendium(self) -> OperationRoundResult:
        op = BackToNormalWorld(self.ctx, ensure_normal_world=True)
        return self.round_by_op_result(op.execute())

    @node_from(from_name='前往大世界')
    @operation_node(name='打开快捷手册')
    def open_compendium(self) -> OperationRoundResult:
        return self.round_by_goto_screen(screen_name='快捷手册-训练')

    @staticmethod
    def _parse_battery_charge_ocr(ocr_result: dict) -> tuple[int, int, int]:
        """从「电量检测」流水线的 OCR 结果中解析三个电量字段 (电量, 储蓄电量, 以太电池)。

        以非数值字符（/）为分界线取左段数字（如 129/240 -> 129），纯数字直接用，无数字跳过；
        每个识别项的检测框中心与三个字段的固定中心锚点比较，归入最近的一个，
        同一字段多个候选时保留离锚点更近的；某字段无候选时该字段补 0。
        即使全部识别失败也返回 (0, 0, 0)，不抛异常。
        """
        # 三个字段的检测框中心锚点(相对裁剪区域), 来自测试样例统计
        field_centers = (173, 348, 485)

        # 解析文本项: 以 / 分界取左段数字, 纯数字直接用, 无数字跳过
        items: list[tuple[float, int]] = []  # (框中心x, value)
        for text, match_list in (ocr_result or {}).items():
            if match_list is None:
                continue
            for match in match_list:
                value = str_utils.get_positive_digits(text.split('/')[0], None)
                if value is None:
                    continue
                items.append((match.x + match.w / 2, value))

        # 每个识别项归入最近的字段锚点; 同一字段多个候选时保留离锚点更近的
        slot_values: list[tuple[float, int] | None] = [None, None, None]
        for x_center, value in items:
            field_idx = min(range(3), key=lambda i: abs(x_center - field_centers[i]))
            current = slot_values[field_idx]
            if current is None or abs(x_center - field_centers[field_idx]) < abs(current[0] - field_centers[field_idx]):
                slot_values[field_idx] = (x_center, value)

        return (
            slot_values[0][1] if slot_values[0] is not None else 0,
            slot_values[1][1] if slot_values[1] is not None else 0,
            slot_values[2][1] if slot_values[2] is not None else 0,
        )

    @node_from(from_name='打开快捷手册')
    @node_notify(when=NotifyTiming.CURRENT_FAIL)
    @operation_node(name='识别电量')
    def check_battery_charge(self) -> OperationRoundResult:
        """识别快捷手册资源栏中的电量、储蓄电量和以太电池。

        使用「电量检测」流水线：按「快捷手册->以太电池」区域裁剪，再做 HSV 颜色过滤，最后整栏 OCR，
        取数逻辑见 _parse_battery_charge_ocr。
        """
        pipeline_ctx = self.ctx.cv_service.run_pipeline('电量检测', self.last_screenshot)
        battery_charge, backup_battery_charge, ether_battery = self._parse_battery_charge_ocr(pipeline_ctx.ocr_result)

        if not self._same_plan():
            return self.round_fail('计划或游戏日已变更，请重新运行')
        if not any(
            str_utils.get_positive_digits(text.split('/')[0], None) is not None
            and any(abs(m.x + m.w / 2 - 173) < 86 for m in (matches or []))
            for text, matches in (pipeline_ctx.ocr_result or {}).items()
        ) or not 0 <= battery_charge <= 999:
            return self.round_retry('电量未确认', wait=1)
        if self.pending_drop:
            if self.summary['last'] <= battery_charge:
                return self.round_retry('未确认电量下降，停止追加挑战', wait=1)
        self.pending_drop = False
        self.summary.setdefault('first', battery_charge)
        self.summary['last'] = battery_charge
        self.summary.setdefault('readings', []).append(
            [battery_charge, backup_battery_charge, ether_battery]
        )
        save_receipt('电量', self.last_screenshot, f'剩余 {battery_charge}', repeat=True)
        self.run_record.update('power_summary', deepcopy(self.summary))
        self.battery_charge = battery_charge
        self.backup_battery_charge = backup_battery_charge
        self.ether_battery = ether_battery
        self.run_record.record_current_charge_power(self.battery_charge)
        log.info('剩余电量 %s 储蓄电量 %s 以太电池 %s', self.battery_charge, self.backup_battery_charge, self.ether_battery)
        # 每一类活动只检查一次，挑战后用最新电量检查另一类。
        if self.config.double_reward and not self.double_reward_checked:
            self.double_reward_checked = True
            return self.round_success('查看双倍活动')
        return self.round_success('查找候选计划')

    @staticmethod
    def _is_reward_event(activity_text: str) -> bool:
        """活动横幅是否包含多倍奖励，多倍活动通常为双倍或三倍。"""
        normalized = ''.join(activity_text.split())
        return any(text in normalized for text in ('双倍', '二倍', '三倍'))

    @staticmethod
    def _get_reward_times(reward_times_text: str) -> int | None:
        """要求完整的剩余/总数，忽略同一行前缀文字。"""
        match = re.fullmatch(r'[^0-9]*([0-9]{1,2})/([0-9]{1,2})', ''.join(reward_times_text.split()))
        if not match:
            return None
        left, total = map(int, match.groups())
        return left if 0 <= left <= total and total > 0 else None

    @node_from(from_name='识别电量', status='查看双倍活动')
    @operation_node(name='查看双倍活动')
    def check_double_reward_event(self) -> OperationRoundResult:
        """检查实战模拟室和区域巡防的多倍活动，并按剩余次数和当前电量生成临时计划。"""
        # 两个栏目的横幅布局相同：左侧识别活动倍数，右侧识别剩余/总次数
        activity_area = self.ctx.screen_loader.get_area(
            '快捷手册', '多倍活动存在特征区'
        )
        reward_times_area = self.ctx.screen_loader.get_area(
            '快捷手册', '多倍活动剩余次数区'
        )
        event_list = (
            ('实战模拟室', 20),  # 每张怪物卡 20 电量
            ('区域巡防', 60),  # 每次 60 电量
        )

        # 依次切换到实战模拟室和区域巡防两个栏目，并使用相同的横幅区域来检查对应的多倍活动
        if self.config.rotate_basic:
            event_list = event_list[::-1]
        for category_name, charge_per_run in event_list:
            if category_name in self.bonus_seen:
                continue
            op = TransportByCompendium(self.ctx, '训练', category_name)
            op_result = self.round_by_op_result(op.execute())
            if not op_result.is_success:
                return op_result

            # 横幅文案部分（多倍活动存在特征区），用于判断是否有多倍活动
            screen = self.screenshot()
            activity_part = cv2_utils.crop_image_only(screen, activity_area.rect)
            activity_text = self.ctx.ocr.run_ocr_single_line(activity_part)
            if not self._is_reward_event(activity_text):
                self.bonus_seen.add(category_name)
                continue

            # 横幅数字部分（多倍活动剩余次数区），实战模拟室可指卡片数量，区域巡防可指挑战次数
            reward_times_part = cv2_utils.crop_image_only(screen, reward_times_area.rect)
            reward_times_text = self.ctx.ocr.run_ocr_single_line(reward_times_part)
            times_left = self._get_reward_times(reward_times_text)
            if times_left is None:
                return self.round_retry('多倍活动识别出错', wait=1)

            # 活动倍数不影响消耗，执行数量取活动剩余数量与当前电量可承担数量的较小值
            self.bonus_seen.add(category_name)
            executable_times = min(self.battery_charge // charge_per_run, times_left)
            if executable_times <= 0:
                continue

            # 执行数量：实战模拟室选对应数量的卡片（游戏内上限为5）进行单次挑战，区域巡防按对应次数进行多次挑战
            if category_name == '实战模拟室':
                # 实战模拟室活动总数通常固定为5，所以「剩余/总数」可在单次挑战中搞定
                temp_plan = self.config.combat_simulation_double_reward_config
                if self.config.rotate_basic:
                    temp_plan = rotate_material(temp_plan, self.plan_day, self.config.get('rotation_anchor', '20240101'))
                executable_times = min(executable_times, 5)
                temp_plan.guarded_cards = True
                temp_plan.card_num = str(executable_times)
                temp_plan.run_times = 0
                temp_plan.plan_times = 1
            else:
                # 区域巡防活动总数通常为2，活动剩余次数=多次挑战次数
                temp_plan = self.config.area_patrol_double_reward_config
                if temp_plan.category_name != category_name:
                    continue
                temp_plan = patrol_bonus(temp_plan, self.config.plan_list, executable_times)
                if temp_plan is None:
                    continue
                executable_times = temp_plan.plan_times - temp_plan.run_times
            try:
                validate_plan([temp_plan], self.ctx.compendium_service, loop=False, restore='不使用')
            except ValueError as exc:
                return self.round_fail(str(exc))
            self.double_reward_checked = len(self.bonus_seen) == len(event_list)

            temp_plan.skipped = False
            self.temp_plan = temp_plan
            self.activity_id = temp_plan.plan_id
            log.info('识别到%s多倍活动，计划执行%s次', category_name, executable_times)
            return self.round_success()

        return self.round_success('无多倍活动')

    @node_from(from_name='识别电量', status='查找候选计划')
    @node_from(from_name='查看双倍活动')
    @node_from(from_name='判断是否执行', status=STATUS_FIND_NEXT_PLAN)
    @operation_node(name='查找候选计划')
    def find_next_plan(self) -> OperationRoundResult:
        """
        查找计划列表中的下一个候选计划

        找到后更新 self.current_plan；是否执行交给后续节点判断。
        """
        if self.temp_plan is not None:
            self.current_plan = self.temp_plan
            return self.round_success()

        if self.with_remaining:
            candidates = [
                p for p in self.config.plan_list if not p.stock_goal
                or (not self.config.follow_agent and p.plan_id not in self.checked_stock)
            ]
            self.current_plan = next_with_remaining(candidates, self.battery_charge)
            if (self.config.follow_agent and not self.goal_done and self.battery_charge >= 20
                    and (self.current_plan is None or self.current_plan.use_remaining)):
                from zzz_od.application.charge_plan.training_goal import training_target

                try:
                    goal = training_target(self.ctx, self.config.target_agent)
                except ValueError as exc:
                    return self.round_fail(str(exc))
                if goal is None:
                    self.goal_done = True
                elif goal.estimated_charge_power > self.battery_charge:
                    return self.round_success(ChargePlanApp.STATUS_ROUND_FINISHED)
                else:
                    self.temp_plan = self.current_plan = goal
            if self.current_plan is None:
                remaining = next((p for p in candidates if p.stock_goal and not p.skipped), None)
                if remaining is None:
                    remaining = next((p for p in candidates if p.use_remaining and not p.skipped), None)
                if remaining and remaining.estimated_charge_power > self.battery_charge:
                    self.summary['minimum'] = remaining.estimated_charge_power
                elif self.config.follow_agent and self.goal_done:
                    self.summary['stop'] = '已核对特训目标，本轮结束'
                elif self.checked_stock:
                    self.summary['stop'] = '库存目标已达标，保留余电'
                return self.round_success(ChargePlanApp.STATUS_ROUND_FINISHED)
            return self.round_success()

        # 检查是否所有计划都已完成
        if self.config.all_plan_finished():
            # 如果开启了循环模式且所有计划已完成，重置计划并继续
            if self.config.loop:
                self.last_tried_plan = None
                self.config.reset_plans()
            else:
                return self.round_success(ChargePlanApp.STATUS_ROUND_FINISHED)

        candidate_plan = self.config.get_next_plan(self.last_tried_plan)
        if candidate_plan is None:
            return self.round_fail(ChargePlanApp.STATUS_NO_PLAN)

        self.current_plan = candidate_plan
        return self.round_success()

    @node_from(from_name='查找候选计划')
    @operation_node(name='判断是否执行')
    def check_before_transport(self) -> OperationRoundResult:
        if self.current_plan is self.temp_plan:
            return self.round_success()

        # 未知类型会返回 0，交给副本内流程继续判断真实消耗
        need_battery_charge = self.current_plan.estimated_charge_power
        if need_battery_charge <= 0 or self.battery_charge >= need_battery_charge:
            return self.round_success()

        if self._can_restore_charge(need_battery_charge - self.battery_charge):
            return self.round_success()

        if not self.config.skip_plan:
            self.summary['minimum'] = need_battery_charge
            return self.round_success(ChargePlanApp.STATUS_ROUND_FINISHED)

        self.current_plan.skipped = True
        self.last_tried_plan = self.current_plan
        return self.round_success(ChargePlanApp.STATUS_FIND_NEXT_PLAN)

    def _can_restore_charge(self, required_charge: int) -> bool:
        if not self.config.is_restore_charge_enabled:
            return False

        restore_charge = self.config.restore_charge
        return (
            restore_charge in (
                RestoreChargeEnum.BACKUP_ONLY.value.value,
                RestoreChargeEnum.BOTH.value.value,
            )
            and self.backup_battery_charge >= required_charge
        ) or (
            restore_charge in (
                RestoreChargeEnum.ETHER_ONLY.value.value,
                RestoreChargeEnum.BOTH.value.value,
            )
            and self.ether_battery * 60 >= required_charge
        )

    @node_from(from_name='判断是否执行')
    @operation_node(name='传送')
    def transport(self) -> OperationRoundResult:
        if not self._same_plan():
            return self.round_fail('体力计划已变更')
        self.before_runs = self.current_plan.run_times
        if self.current_plan.category_name == '合成电池':
            return self.round_success('合成电池')

        if self.current_plan.stock_goal:
            from zzz_od.application.charge_plan.stock_goal import StockReader, limits

            item = self.current_plan
            if len(limits(item.target_quantity)) == 3:
                key = item.material_name
                if key not in self.basic_counts:
                    if not BackToNormalWorld(self.ctx, ensure_normal_world=True).execute().success:
                        return self.round_fail('无法返回街区核对库存')
                    try:
                        self.basic_counts[key] = StockReader(self.ctx).basic(key)
                    except ValueError as exc:
                        return self.round_fail(str(exc))
                item.basic_quantity = self.basic_counts[key]
        op = TransportByCompendium(self.ctx,
                                   self.current_plan.tab_name,
                                   self.current_plan.category_name,
                                   self.current_plan.mission_type_name)
        return self.round_by_op_result(op.execute())

    @node_from(from_name='传送', status='合成电池')
    @operation_node(name='合成电池')
    def exchange_ether_battery(self) -> OperationRoundResult:
        op = ExchangeEtherBattery(self.ctx, self.current_plan)
        return self.round_by_op_result(op.execute())

    @node_from(from_name='传送')
    @operation_node(name='识别副本分类')
    def check_mission_type(self) -> OperationRoundResult:
        return self.round_success(self.current_plan.category_name)

    @node_from(from_name='识别副本分类', status='实战模拟室')
    @operation_node(name='实战模拟室')
    def combat_simulation(self) -> OperationRoundResult:
        op = CombatSimulation(self.ctx, self.current_plan)
        return self.round_by_op_result(op.execute())

    @node_from(from_name='识别副本分类', status='区域巡防')
    @operation_node(name='区域巡防')
    def area_patrol(self) -> OperationRoundResult:
        op = AreaPatrol(self.ctx, self.current_plan)
        return self.round_by_op_result(op.execute())

    @node_from(from_name='识别副本分类', status='专业挑战室')
    @operation_node(name='专业挑战室')
    def expert_challenge(self) -> OperationRoundResult:
        op = ExpertChallenge(self.ctx, self.current_plan)
        return self.round_by_op_result(op.execute())

    @node_from(from_name='识别副本分类', status='恶名狩猎')
    @operation_node(name='恶名狩猎')
    def notorious_hunt(self) -> OperationRoundResult:
        op = NotoriousHunt(self.ctx, self.current_plan, use_charge_power=True)
        return self.round_by_op_result(op.execute())

    @node_from(from_name='实战模拟室', success=True)
    @node_from(from_name='实战模拟室', success=False)
    @node_from(from_name='区域巡防', success=True)
    @node_from(from_name='区域巡防', success=False)
    @node_from(from_name='专业挑战室', success=True)
    @node_from(from_name='专业挑战室', success=False)
    @node_from(from_name='恶名狩猎', success=True)
    @node_from(from_name='恶名狩猎', success=False)
    @node_from(from_name='合成电池', success=True)
    @node_from(from_name='合成电池', success=False)
    @operation_node(name='挑战完成')
    def challenge_complete(self) -> OperationRoundResult:
        return self._record_challenge()

    def _record_challenge(self) -> OperationRoundResult:
        if self.current_plan.stock_goal and self.previous_node.is_success and self.current_plan.stock_reading:
            from zzz_od.application.charge_plan.stock_goal import limits, needed

            item = self.current_plan
            target = limits(item.target_quantity)
            enough = not needed(item.stock_reading, target)
            self.summary.setdefault('stock', {})[item.material_name] = {
                'value': list(item.stock_reading), 'target': list(target), 'met': enough,
            }
            if enough:
                self.checked_stock.add(self.current_plan.plan_id)
                self.last_tried_plan = None
                return self.round_success('库存已达标')
        count = self.current_plan.run_times - self.before_runs
        if count > 0:
            name = self.current_plan.mission_name or self.current_plan.mission_type_name or self.current_plan.category_name
            counts = self.summary['counts']
            counts[name] = counts.get(name, 0) + count
            item = self.current_plan
            if item.category_name == '实战模拟室' and str(item.card_num) in ('1', '2', '3', '4', '5'):
                cards = self.summary.setdefault('cards', {})
                cards[name] = cards.get(name, 0) + count * int(item.card_num)
            self.summary.setdefault('stages', []).append({
                'name': name, 'count': count, 'category': item.category_name,
                'material': getattr(item, 'material_name', ''),
                'cards': int(item.card_num) if item.category_name == '实战模拟室'
                and str(item.card_num) in ('1', '2', '3', '4', '5') else 0,
            })
            if item.plan_id == self.activity_id:
                bonus = self.summary.setdefault('bonus', {})
                bonus[name] = bonus.get(name, 0) + count
                self.activity_id = None
            self.run_record.update('power_summary', deepcopy(self.summary))
        if not self.previous_node.is_success or count < 1:
            return self.round_fail('未确认挑战成功，不再追加刷本')
        self.last_tried_plan = None
        self.pending_drop = self.with_remaining
        if self.current_plan is self.temp_plan:
            self.temp_plan = None
        return self.round_success()

    @node_from(from_name='实战模拟室', status=CombatSimulation.STATUS_CHARGE_NOT_ENOUGH)
    @node_from(from_name='区域巡防', status=AreaPatrol.STATUS_CHARGE_NOT_ENOUGH)
    @node_from(from_name='专业挑战室', status=ExpertChallenge.STATUS_CHARGE_NOT_ENOUGH)
    @node_from(from_name='恶名狩猎', status=NotoriousHunt.STATUS_CHARGE_NOT_ENOUGH)
    @node_from(from_name='恶名狩猎', status=NotoriousHunt.STATUS_BLOCKED_BY_LEFT_TIMES)
    @node_from(from_name='实战模拟室', status=ChooseNextOrFinishAfterBattle.STATUS_AGENT_PLAN_FINISHED)
    @node_from(from_name='区域巡防', status=ChooseNextOrFinishAfterBattle.STATUS_AGENT_PLAN_FINISHED)
    @node_from(from_name='专业挑战室', status=ChooseNextOrFinishAfterBattle.STATUS_AGENT_PLAN_FINISHED)
    @node_from(from_name='恶名狩猎', status=ChooseNextOrFinishAfterBattle.STATUS_AGENT_PLAN_FINISHED)
    @node_from(from_name='传送', success=False, status='找不到 代理人方案培养')
    @operation_node(name='跳过或结束计划')
    def skip_plan_or_finish(self) -> OperationRoundResult:
        is_agent_plan = self.current_plan.is_agent_plan
        is_blocked_by_left_times = (
            self.previous_node.status == NotoriousHunt.STATUS_BLOCKED_BY_LEFT_TIMES
        )
        if self.current_plan.run_times > self.before_runs:
            result = self._record_challenge()
            if result.is_success:
                return self.round_success(ChargePlanApp.STATUS_FIND_NEXT_PLAN)
            return result
        if self.current_plan.use_remaining or self.current_plan.stock_goal or self.current_plan is self.temp_plan:
            return self.round_success(ChargePlanApp.STATUS_ROUND_FINISHED)
        if self.config.skip_plan or is_agent_plan or is_blocked_by_left_times:
            # 标记当前计划为跳过，继续尝试下一个
            self.current_plan.skipped = True
            self.last_tried_plan = self.current_plan
            if self.current_plan is self.temp_plan:
                self.temp_plan = None
            return self.round_success(ChargePlanApp.STATUS_FIND_NEXT_PLAN)
        else:
            # 不跳过，直接结束本轮计划
            self.last_tried_plan = None
            if self.current_plan is self.temp_plan:
                self.temp_plan = None
            return self.round_success(ChargePlanApp.STATUS_ROUND_FINISHED)

    @node_from(from_name='跳过或结束计划', status=STATUS_ROUND_FINISHED)
    @node_from(from_name='查找候选计划', status=STATUS_ROUND_FINISHED)
    @node_from(from_name='判断是否执行', status=STATUS_ROUND_FINISHED)
    @node_notify(when=NotifyTiming.CURRENT_DONE, detail=True)
    @operation_node(name='返回大世界')
    def back_to_world(self) -> OperationRoundResult:
        op = BackToNormalWorld(self.ctx)
        op_result = op.execute()
        if op_result.success and 'last' in self.summary:
            self.summary['finished'] = True
            self.summary['patrol'] = [
                [p.mission_type_name, p.run_times, p.plan_times]
                for p in self.config.plan_list if p.category_name == '区域巡防'
                and not p.use_remaining and not p.is_agent_plan and p.plan_times > 0
            ]
            self.summary['daily_reset'] = self.config.daily_reset_plan_times
            self.summary['bonus_checked'] = bool(self.bonus_seen)
            self.run_record.update('power_summary', deepcopy(self.summary))
        return self.round_by_op_result(op_result, status=f'剩余电量 {self.battery_charge}')


def __debug():
    ctx = ZContext()
    ctx.init()
    ctx.run_context.start_running()
    app = ChargePlanApp(ctx)
    app.config.plan_list = [
        ChargePlanItem(
            tab_name='训练',
            category_name='恶名狩猎',
            mission_type_name='猎血清道夫',
            level='默认等级',
            auto_battle_config='全配队通用',
            plan_times=1,
            predefined_team_idx=-1,
        )
    ]
    app.config.data['loop'] = False
    app.execute()


if __name__ == '__main__':
    __debug()
