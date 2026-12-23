"""将一轮的已核实回执拼成一张手机可读的长图。"""
from __future__ import annotations

from functools import lru_cache
from io import BytesIO
from typing import TYPE_CHECKING

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from zzz_od.application.charge_plan.power_summary import material, stage_cost
from zzz_od.application.one_dragon_app.round_album import JOBS

if TYPE_CHECKING:
    from zzz_od.application.one_dragon_app.qq_report import DailyReport

INK = '#121316'
PAPER = '#F6F6F7'
LIME = '#DBFF40'
SUB = '#C0C2CA'
WARN = '#FF936C'
WIDTH = 1080


@lru_cache(maxsize=64)
def font(size: int, number: bool = False) -> ImageFont.FreeTypeFont:
    if number:
        return ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Black.ttf', size)
    return ImageFont.truetype('/System/Library/Fonts/STHeiti Medium.ttc', size, index=1)


def draw_card(report: DailyReport, data: dict) -> np.ndarray:
    from zzz_od.application.one_dragon_app.qq_report import NAMES

    success = report.complete and all(v is True for v in report.results.values())
    done = sum(v is True for v in report.results.values())
    jobs = [j for j in report.results if j in JOBS]
    album = report.album
    stages = data.get('stages', [])
    readings = data.get('readings', [])
    costs = [stage_cost(row) for row in stages]
    total = sum(costs) if costs and all(costs) else 0
    extra = [s for s in album if s.page == '月卡']
    status = '游戏已退出' if report.closed else ('退出状态未核实' if report.launched else '')
    captions = [f'{s.page}　{s.text}' for s in extra]
    if report.reason:
        captions.append(report.reason)
    captions.extend(
        f'{NAMES[j]}　未取得确认截图' for j in jobs
        if not any(s.page.removesuffix('奖励') in JOBS[j] for s in album)
    )
    stock = data.get('stock', {})
    for name, line in stock.items():
        value = '/'.join(map(str, line['value']))
        target = '/'.join(map(str, line['target']))
        when = '库存已达标' if line['met'] else '出战前'
        captions.append(f'{name}　{when} {value}　目标 {target}')
    # 登录奖励和常规任务按实际出现顺序保留，电量栏数字另有专门位置。
    shots = [s for s in album if s.jpeg]
    pairs = (len(shots) + 1) // 2
    rows = 344
    header = 206 + (251 if data else 0) + len(captions) * 54 + 108
    canvas = Image.new('RGB', (WIDTH, header + pairs * rows + 85), INK)
    pen = ImageDraw.Draw(canvas)

    def label(x: int, y: int, text: str, size: int, color: str = PAPER,
              width: int = 990, *, bold: bool = False, number: bool = False) -> None:
        face = font(size, number)
        while face.getlength(text) > width and size > 22:
            size -= 2
            face = font(size, number)
        if face.getlength(text) > width:
            while text and face.getlength(text + '…') > width:
                text = text[:-1]
            text += '…'
        pen.text((x, y), text, font=face, fill=color, anchor='lt', stroke_width=int(bold), stroke_fill=color)

    pen.rounded_rectangle((42, 36, 104, 82), 11, fill=LIME)
    pen.polygon([(74, 41), (91, 41), (77, 56), (91, 56), (60, 77), (70, 62), (55, 62)], fill=INK)
    label(120, 44, '绝区零一条龙', 31, bold=True)
    label(690, 45, f'{report.started_at:%Y.%m.%d}   任务报告', 27, SUB)
    label(41, 99, report.label + ('已完成' if success else '未完成'), 55, width=690, bold=True)
    label(786, 87, f'{done} / {len(report.results)}', 65, LIME if success else WARN, 245, number=True)
    label(44, 167, f'{report.started_at:%H:%M} 开始   ·   用时 {report.elapsed // 60} 分 {report.elapsed % 60:02d} 秒'
          + (f'   ·   {status}' if status else ''), 26, SUB)
    y = 206
    if data:
        pen.rounded_rectangle((42, y + 10, WIDTH - 42, y + 240), 26, fill=LIME)
        first = data.get('first', '—')
        last = data.get('last') if data.get('finished') else None
        label(74, y + 35, f'刷本消耗 {total} 电量' if total else '手册电量记录', 32, INK, bold=True)
        if total and isinstance(last, int) and isinstance(first, int) and 0 < last - first + total <= 10:
            label(755, y + 37, f'期间回升 {last - first + total} 点', 25, INK)
        values = [str(row[0]) for row in readings] if 1 < len(readings) <= 4 and last is not None else [
            str(first), str(last) if last is not None else '待复核']
        label(74, y + 83, '   →   '.join(values), 64, INK, width=915, bold=True)
        pen.line((74, y + 162, 1006, y + 162), fill='#A0B833', width=2)
        summary = '   /   '.join(f"{s['name']} ×{s['count']}" + (f'  −{c}' if c else '')
                                 for s, c in zip(stages, costs, strict=True))
        label(74, y + 185, summary or '以本轮手册读数为准', 27, INK, width=916)
        y += 251
    for line in captions:
        label(48, y + 18, line, 26, WARN if line == report.reason or '未取得' in line else PAPER)
        y += 54
    pen.rectangle((44, y + 38, 53, y + 71), fill=LIME)
    label(70, y + 36, '任务与奖励', 36, bold=True)
    label(423, y + 43, f'本轮共 {len(shots)} 张截图  ·  按任务顺序排列', 25, SUB, width=600)

    fight = 0
    battle_rows = [s for s in stages for _ in range(s['count'])]
    align = len(battle_rows) == sum(s.page == '战斗结算' for s in shots)
    for index, shot in enumerate(shots):
        x, top = 42 + index % 2 * 507, header + index // 2 * rows
        wide = index == len(shots) - 1 and index % 2 == 0
        card_w = 996 if wide else 489
        page, desc = shot.page, shot.text
        job = next((j for j in jobs if page.removesuffix('奖励') in JOBS[j]), None)
        color = WARN if job and report.results[job] is not True else LIME
        if page == '战斗结算':
            if align:
                stage = battle_rows[fight]
                page = f"第 {fight + 1} 场 · {stage['name']}"
                cost = stage_cost(stage) // stage['count']
                desc = ' · '.join(filter(None, [material(stage), f'−{cost} 电量' if cost else '', desc]))
            fight += 1
        if page == '活跃度':
            page = '活跃度 · 档位复核'
        if page == '电量' and shot is next((s for s in reversed(shots) if s.page == '电量'), None):
            page = '剩余电量' if data.get('finished') else '末次电量读数'
        if not desc:
            desc = '领取弹窗' if page.endswith('奖励') else '本轮画面'
        pen.rounded_rectangle((x, top, x + card_w, top + 323), 20, fill='#24262D', outline='#373A41')
        with Image.open(BytesIO(shot.jpeg)) as source:
            shot_img = source.convert('RGB')
        if shot.page == '丽都周纪':
            # 纵向五档折为两列，保持原图每一行的纵横比。
            w, h = shot_img.size
            half = 366
            panel = Image.new('RGB', (w * 2 + 8, h - half), '#101114')
            panel.paste(shot_img.crop((0, 0, w, half)), (0, (h - 2 * half) // 2))
            panel.paste(shot_img.crop((0, half, w, h)), (w + 8, 0))
            shot_img = panel
        frame = ImageOps.pad(shot_img, (card_w - 4, 207), color='#111215', method=Image.Resampling.LANCZOS)
        canvas.paste(frame, (x + 2, top + 2))
        label(x + 18, top + 228, page, 30, color, width=card_w - 36, bold=True)
        label(x + 18, top + 275, desc, 24, PAPER, width=card_w - 36)
    pen.line((42, canvas.height - 69, 1038, canvas.height - 69), fill='#43464F', width=2)
    label(46, canvas.height - 45, '仅统计本轮结算  ·  物品数量以游戏为准', 24, SUB)
    label(824, canvas.height - 45, status, 24, LIME, width=210)
    if canvas.height > 6000:
        canvas.thumbnail((WIDTH, 6000), Image.Resampling.LANCZOS)
    return np.asarray(canvas)
