#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""MD 学习路径时间线 — 方案 A"""

import os

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
svg_path = os.path.join(output_dir, 'md_learning_path.svg')

STAGES = [
    {
        'title': '理论基础',
        'period': '0 ~ 1 个月',
        'color': '#2563eb', 'bg': '#eff6ff', 'bd': '#bfdbfe',
        'goals': ['掌握统计力学基础', '理解 MD 原理与力场概念'],
        'resources': ['📖 Hollingsworth &amp; Dror (2018) 综述', '📖 Frenkel &amp; Smit 第1-4章', '📺 MD 入门视频课程'],
    },
    {
        'title': '工具入门',
        'period': '1 ~ 3 个月',
        'color': '#059669', 'bg': '#ecfdf5', 'bd': '#a7f3d0',
        'goals': ['安装 GROMACS', '完成第一个模拟', '学会 VMD 基础操作'],
        'resources': ['⚙️ GROMACS 官方小蛋白教程', '📺 mdtutorials.com 溶菌酶教程', '🔭 VMD 可视化入门'],
    },
    {
        'title': '首个项目',
        'period': '3 ~ 6 个月',
        'color': '#7c3aed', 'bg': '#f5f3ff', 'bd': '#ddd6fe',
        'goals': ['独立完成 EM→NVT→NPT→Production', '学会 RMSD/RMSF/SASA 分析'],
        'resources': ['💊 蛋白-配体复合物模拟', '🎨 PyMOL 结构图绘制', '🐍 MDAnalysis Python 分析'],
    },
    {
        'title': '深入学习',
        'period': '6 ~ 12 个月',
        'color': '#ea580c', 'bg': '#fff7ed', 'bd': '#fed7aa',
        'goals': ['掌握自由能计算方法', '学会增强采样', '膜蛋白模拟流程'],
        'resources': ['⚡ PLUMED Masterclass 全套', '🧫 CHARMM-GUI 膜蛋白构建', '🧪 GAFF/CGenFF 参数化'],
    },
    {
        'title': '进阶方向',
        'period': '12 个月+',
        'color': '#dc2626', 'bg': '#fef2f2', 'bd': '#fecaca',
        'goals': ['选择专项深耕', '参与开源项目', '发表研究论文'],
        'resources': ['💊 FEP+ 高精度自由能', '🧬 极化力场 (AMOEBA/Drude)', '🤖 ML 力场 (ANI/MACE)', '🏫 CECAM/BioExcel 培训'],
    },
]

# ── Layout ───────────────────────────────────────────────────
CW = 1200
CH = 420

# Timeline
TL_Y = 52
TL_X1 = 60
TL_X2 = 1140

# Card
CW2 = 200
CH2 = 210
CARD_Y = 80

# Card positions along timeline
N = len(STAGES)
step = (TL_X2 - TL_X1) / (N - 1)
CX = [int(TL_X1 + i * step) for i in range(N)]

# ── Helper ───────────────────────────────────────────────────
def wrap_lines(text, max_len=14):
    """Wrap text into lines."""
    if len(text) <= max_len:
        return [text]
    mid = text.rfind(' ', 0, max_len)
    if mid > 0:
        return [text[:mid], text[mid + 1:]]
    return [text[:max_len], text[max_len:]]

# ── Build SVG ────────────────────────────────────────────────
lines = []
lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 {CW} {CH}">')
lines.append('<style>')
lines.append('  text { font-family: "Helvetica Neue", Arial, "PingFang SC", "Microsoft YaHei", "SimHei", sans-serif; }')
lines.append('  .title  { font-size: 22px; font-weight: 700; fill: #111827; }')
lines.append('  .sub    { font-size: 13px; fill: #6b7280; }')
lines.append('  .stage  { font-size: 14px; font-weight: 600; fill: #ffffff; }')
lines.append('  .period { font-size: 11px; fill: #ffffff; opacity: 0.85; }')
lines.append('  .goal   { font-size: 12px; fill: #374151; }')
lines.append('  .res    { font-size: 11px; fill: #6b7280; }')
lines.append('</style>')

# ── Background ───────────────────────────────────────────────
lines.append(f'<rect width="{CW}" height="{CH}" fill="#ffffff"/>')

# ── Title ────────────────────────────────────────────────────
lines.append(f'<text x="{CW // 2}" y="28" class="title" text-anchor="middle">MD 学习路径：从入门到精通</text>')
lines.append(f'<text x="{CW // 2}" y="48" class="sub" text-anchor="middle">按阶段规划学习内容与资源</text>')

# ── Timeline ─────────────────────────────────────────────────
# Main line
lines.append(f'<line x1="{TL_X1}" y1="{TL_Y}" x2="{TL_X2}" y2="{TL_Y}" stroke="#d1d5db" stroke-width="3"/>')

# Timeline dots + labels
for i, s in enumerate(STAGES):
    x = CX[i]
    c = s['color']
    # Dot
    lines.append(f'<circle cx="{x}" cy="{TL_Y}" r="8" fill="{c}" stroke="#ffffff" stroke-width="2"/>')
    # Period label (below timeline)
    lines.append(f'<text x="{x}" y="{TL_Y + 20}" fill="#9ca3af" font-size="11px" text-anchor="middle">{s["period"]}</text>')

# Arrowhead at end
lines.append(f'<polygon points="{TL_X2 + 8},{TL_Y - 6} {TL_X2 + 8},{TL_Y + 6} {TL_X2},{TL_Y}" fill="#d1d5db"/>')

# ── Cards ────────────────────────────────────────────────────
for i, s in enumerate(STAGES):
    x = CX[i]
    card_left = x - CW2 // 2
    c = s['color']; bg = s['bg']; bd = s['bd']

    # Shadow
    lines.append(f'<rect x="{card_left + 2}" y="{CARD_Y + 2}" width="{CW2}" height="{CH2}" rx="10" fill="#0000000a"/>')
    # Body
    lines.append(f'<rect x="{card_left}" y="{CARD_Y}" width="{CW2}" height="{CH2}" rx="10" fill="{bg}" stroke="{bd}" stroke-width="1.5"/>')

    # Header
    lines.append(f'<rect x="{card_left}" y="{CARD_Y}" width="{CW2}" height="36" rx="10" fill="{c}"/>')
    lines.append(f'<rect x="{card_left}" y="{CARD_Y + 26}" width="{CW2}" height="10" fill="{c}"/>')
    lines.append(f'<text x="{card_left + CW2 // 2}" y="{CARD_Y + 24}" class="stage" text-anchor="middle">{s["title"]}</text>')

    # Goals
    goals_y = CARD_Y + 52
    for g in s['goals']:
        lines.append(f'<text x="{card_left + 12}" y="{goals_y}" class="goal">▸ {g}</text>')
        goals_y += 20

    # Divider
    div_y = CARD_Y + 108
    lines.append(f'<line x1="{card_left + 12}" y1="{div_y}" x2="{card_left + CW2 - 12}" y2="{div_y}" stroke="{bd}" stroke-width="1" opacity="0.7"/>')

    # Resources label
    lines.append(f'<text x="{card_left + 12}" y="{div_y + 16}" fill="#9ca3af" font-size="10px" letter-spacing="1px">推荐资源</text>')

    # Resources
    res_y = div_y + 34
    for r in s['resources']:
        lines.append(f'<text x="{card_left + 12}" y="{res_y}" class="res">{r}</text>')
        res_y += 18

lines.append('</svg>')

with open(svg_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print(f'SVG: {svg_path}')