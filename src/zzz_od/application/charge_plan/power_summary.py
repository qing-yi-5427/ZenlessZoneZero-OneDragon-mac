"""只汇总本轮手册读数和任务结算，避免复用旧的截图或记录。"""
from __future__ import annotations

from pathlib import Path

import yaml


class PowerSummary:
    def __init__(self, base: Path, instance: int) -> None:
        self.folder = base / 'config' / f'{instance:02d}' / 'app_run_record'
        self.before = {r['id'] for r in self.read() if isinstance(r.get('id'), str)}

    def read(self) -> list[dict]:
        rows = []
        for name in ('charge_plan', 'charge_plan_evening'):
            path = self.folder / f'{name}.yml'
            try:
                data = yaml.safe_load(path.read_text())
            except (OSError, yaml.YAMLError):
                continue
            if isinstance(data, dict) and isinstance(data.get('power_summary'), dict):
                rows.append(data['power_summary'])
        return rows

    def current(self) -> dict:
        new = [r for r in self.read() if isinstance(r.get('id'), str) and r['id'] and r['id'] not in self.before]
        return new[0] if len(new) == 1 else {}

    def render(self) -> str:
        data = self.current()
        first, last = data.get('first'), data.get('last')
        if not all(type(v) is int and 0 <= v <= 999 for v in (first, last)):
            return '本轮电量未核实'
        counts = data.get('counts', {})
        lines = []
        if data.get('finished'):
            delta = first - last
            change = f'净减少 {delta}' if delta >= 0 else f'净增加 {-delta}'
            lines.append(f'电量 {first} → {last}（{change}）')
        else:
            lines.append(f'开始电量 {first}，结束电量未核实')
        stages = data.get('stages', [])
        costs = [stage_cost(row) for row in stages]
        if stages and all(costs):
            total = sum(costs)
            change = last - first + total
            extra = f'，期间回升 {change}' if data.get('finished') and 0 < change <= 10 else ''
            lines.append(f'按结算场次计算消耗 {total}{extra}')
        for name, count in counts.items():
            if type(count) is not int or count < 1:
                continue
            line = f'{name} {count} 次'
            cards = data.get('cards', {}).get(name)
            if cards:
                line += f' · 共 {cards} 张卡'
            entries = [row for row in stages if row.get('name') == name]
            if entries:
                goods = '、'.join(dict.fromkeys(material(row) for row in entries if material(row)))
                if goods and goods != name:
                    line += f' · {goods}'
                if all(stage_cost(row) for row in entries):
                    line += f' · 消耗 {sum(stage_cost(row) for row in entries)}'
            bonus = data.get('bonus', {}).get(name)
            if bonus:
                line += f' · 含多倍活动 {bonus} 次'
            lines.append(line)
        readings = data.get('readings', [])
        if readings and data.get('finished'):
            _, backup, batteries = readings[-1]
            if backup >= 0 and batteries >= 0:
                lines.append(f'储蓄电量 {backup} · 以太电池 {batteries}')
        if not counts:
            lines.append('本轮无新增结算')
        if data.get('bonus_checked') and not data.get('bonus'):
            lines.append('多倍活动 · 本轮未刷')
        for name, done, total in data.get('patrol', []):
            period = '今日' if data.get('daily_reset') else '计划'
            count = counts.get(name, 0)
            lines.append(f'巡防 · {name} {period} {done}/{total} 次，本轮 {count} 次')
        for name, row in data.get('stock', {}).items():
            quantity = '/'.join(map(str, row['value']))
            target = '/'.join(map(str, row['target']))
            when = '已达标' if row['met'] else '末次出战前'
            grades = '（基础/进阶/特化）' if len(row['value']) == 3 else ''
            if grades:
                lines.extend([f'{name}{grades}', f'{when} {quantity}，目标 {target}'])
            else:
                lines.append(f'{name} · {when} {quantity}，目标 {target}')
        minimum = data.get('minimum')
        if minimum and last < minimum and data.get('finished'):
            lines.append(f'下一场需 {minimum} 电量，还差 {minimum - last}，本轮停止')
        elif data.get('stop') and data.get('finished'):
            lines.append(data['stop'])
        return '\n'.join(lines)


def stage_cost(row: dict) -> int:
    # 只对已知类型和明确的卡数汇总，不从电量差猜场次。
    count = row['count']
    if row['category'] == '实战模拟室':
        return 20 * row['cards'] * count if row.get('cards') in range(1, 6) else 0
    return {'区域巡防': 60, '专业挑战室': 40}.get(row['category'], 0) * count


def material(row: dict) -> str:
    return row.get('material') or ('驱动盘' if row['category'] == '区域巡防' else '')
