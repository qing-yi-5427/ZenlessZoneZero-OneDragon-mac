"""只汇总本轮手册读数和任务结算，避免复用旧的截图或记录。"""
from __future__ import annotations

from pathlib import Path

import yaml


class PowerSummary:
    def __init__(self, base: Path, instance: int) -> None:
        self.folder = base / 'config' / f'{instance:02d}' / 'app_run_record'
        self.before = {r.get('id') for r in self.read()}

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

    def render(self) -> str:
        new = [r for r in self.read() if r.get('id') and r['id'] not in self.before]
        if len(new) != 1:
            return '本轮电量未核实'
        data = new[0]
        first, last = data.get('first'), data.get('last')
        if not all(type(v) is int and 0 <= v <= 999 for v in (first, last)):
            return '本轮电量未核实'
        counts = data.get('counts', {})
        text = '、'.join(f'{k} {n} 次' for k, n in counts.items() if n > 0)
        if not data.get('finished'):
            return (text or '本轮无已确认结算') + '，结束电量未核实'
        return f'{text or "本轮无新增结算"}，电量 {first} → {last}（净减少 {max(0, first - last)}）'
