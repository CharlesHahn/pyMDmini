#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""MD limitations & extensions — top-to-bottom, compact, beautified."""

import os

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
svg_path = os.path.join(output_dir, 'md_limitations_extensions.svg')

GROUPS = [
    {
        'icon': '🧪', 'title': '化学反应',
        'color': '#dc2626', 'bg': '#fef2f2', 'bd': '#fecaca',
        'lims': ['① 不能模拟化学键断裂与生成'],
        'methods': ['QM/MM — 量子/经典混合', 'AIMD — 从头算分子动力学', 'ReaxFF — 反应力场'],
    },
    {
        'icon': '⚡', 'title': '力场精度',
        'color': '#7c3aed', 'bg': '#faf5ff', 'bd': '#e9d5ff',
        'lims': ['② 力场精度不足', '⑩ 力场参数化误差'],
        'methods': ['极化力场 (Drude / AMOEBA)', 'ML力场 (ANI / MACE / NequIP)'],
    },
    {
        'icon': '⏱', 'title': '时空尺度',
        'color': '#2563eb', 'bg': '#eff6ff', 'bd': '#bfdbfe',
        'lims': ['③ 时间尺度受限', '④ 体系规模受限'],
        'methods': ['增强采样 (MetaD / REMD / aMD)', '粗粒化 CG-MD (Martini)', '多尺度方法 (AdResS)', '专用硬件 (Anton 系列)'],
    },
    {
        'icon': '🔬', 'title': '量子效应',
        'color': '#16a34a', 'bg': '#f0fdf4', 'bd': '#bbf7d0',
        'lims': ['⑤ 无法模拟电子激发态', '⑥ 忽视核量子效应'],
        'methods': ['QM/MM (TD-DFT / CASSCF)', 'Surface Hopping 非绝热MD', '路径积分 PIMD / RPMD / CMD'],
    },
    {
        'icon': '🌊', 'title': '环境与采样',
        'color': '#ea580c', 'bg': '#fff7ed', 'bd': '#fed7aa',
        'lims': ['⑦ 固定质子化状态', '⑧ 采样不充分', '⑨ 溶剂模型局限'],
        'methods': ['CpHMD — 恒pH分子动力学', 'MSM — 马尔可夫状态模型', '3D-RISM — 混合溶剂模型'],
    },
]

# ── Layout ─────────────────────────────────────────────────
CW = 240                     # card width
CLH = 115                    # limitation card height
CMH = 155                    # method card height
CGAP = 20                    # gap between cards
MX = 45                      # left margin

N = len(GROUPS)
total_w = N * CW + (N - 1) * CGAP
start_x = (1360 - total_w) // 2
CX = [start_x + i * (CW + CGAP) for i in range(N)]

# Zones
Z1_Y, Z1_H = 52, 150
Z2_Y, Z2_H = 285, 200

# Cards
C1_Y = Z1_Y + 27     # 79
C2_Y = Z2_Y + 27     # 312

# Arrows
A_Y1 = Z1_Y + Z1_H           # 202 — at zone 1 bottom edge
A_Y2 = Z2_Y

# ── Build SVG ──────────────────────────────────────────────
lines = []
lines.append('<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 1360 570">')
lines.append('<style>')
lines.append('  text { font-family: "Helvetica Neue", Arial, "PingFang SC", "Microsoft YaHei", "SimHei", sans-serif; }')
lines.append('  .title  { font-size: 24px; font-weight: 700; fill: #111827; }')
lines.append('  .zlabel { font-size: 13px; font-weight: 600; fill: #9ca3af; letter-spacing: 2px; }')
lines.append('  .hdr    { font-size: 15px; font-weight: 600; fill: #ffffff; }')
lines.append('  .lim    { font-size: 14px; fill: #374151; }')
lines.append('  .mtd    { font-size: 14px; fill: #374151; }')
lines.append('</style>')

# ── Defs ───────────────────────────────────────────────────
lines.append('<defs>')
for g in GROUPS:
    lines.append(f'<marker id="a-{g["title"]}" markerWidth="12" markerHeight="8" refX="10" refY="4" orient="auto">')
    lines.append(f'  <polygon points="0 0, 12 4, 0 8" fill="{g["color"]}"/>')
    lines.append(f'</marker>')
lines.append('</defs>')

# ── Background ─────────────────────────────────────────────
lines.append('<rect width="1360" height="570" fill="#ffffff"/>')

# ── Title ──────────────────────────────────────────────────
lines.append('<text x="680" y="32" class="title" text-anchor="middle">经典分子动力学模拟的局限与拓展方法</text>')

# ── Zone 1: Limitations ────────────────────────────────────
lines.append(f'<rect x="30" y="{Z1_Y}" width="1300" height="{Z1_H}" rx="10" fill="#f8f9fa" stroke="#e5e7eb" stroke-width="1"/>')
lines.append(f'<text x="680" y="{Z1_Y+18}" class="zlabel" text-anchor="middle">经典 MD 的固有局限</text>')

# ── Zone 2: Methods ────────────────────────────────────────
lines.append(f'<rect x="30" y="{Z2_Y}" width="1300" height="{Z2_H}" rx="10" fill="#f8f9fa" stroke="#e5e7eb" stroke-width="1"/>')
lines.append(f'<text x="680" y="{Z2_Y+18}" class="zlabel" text-anchor="middle">拓展方法</text>')

# ── Cards & arrows ─────────────────────────────────────────
for i, g in enumerate(GROUPS):
    cx = CX[i]; cc = cx + CW // 2
    c = g['color']; bg = g['bg']; bd = g['bd']

    # ── Limitation card ────────────────────────────────────
    lines.append(f'<rect x="{cx+1}" y="{C1_Y+1}" width="{CW}" height="{CLH}" rx="8" fill="#00000006"/>')
    lines.append(f'<rect x="{cx}" y="{C1_Y}" width="{CW}" height="{CLH}" rx="8" fill="{bg}" stroke="{bd}" stroke-width="1.5"/>')
    lines.append(f'<rect x="{cx}" y="{C1_Y}" width="{CW}" height="34" rx="8" fill="{c}"/>')
    lines.append(f'<rect x="{cx}" y="{C1_Y+17}" width="{CW}" height="17" fill="{c}"/>')
    lines.append(f'<text x="{cx+12}" y="{C1_Y+23}" class="hdr">{g["icon"]}  {g["title"]}</text>')

    for j, t in enumerate(g['lims']):
        lines.append(f'<circle cx="{cx+14}" cy="{C1_Y+53+j*28}" r="3" fill="{c}" opacity="0.5"/>')
        lines.append(f'<text x="{cx+24}" y="{C1_Y+57+j*28}" class="lim">{t}</text>')

    # ── Method card (no header bar) ─────────────────────────
    lines.append(f'<rect x="{cx+1}" y="{C2_Y+1}" width="{CW}" height="{CMH}" rx="8" fill="#00000006"/>')
    lines.append(f'<rect x="{cx}" y="{C2_Y}" width="{CW}" height="{CMH}" rx="8" fill="{bg}" stroke="{bd}" stroke-width="1.5"/>')
    # Colored top accent bar (4px)
    lines.append(f'<rect x="{cx+8}" y="{C2_Y}" width="{CW-16}" height="4" rx="2" fill="{c}"/>')
    # No title — just the accent bar and methods

    for j, t in enumerate(g['methods']):
        lines.append(f'<text x="{cx+12}" y="{C2_Y+44+j*28}" class="mtd">▸ {t}</text>')

    # ── Arrow ───────────────────────────────────────────────
    lines.append(f'<line x1="{cc}" y1="{A_Y1}" x2="{cc}" y2="{A_Y2}" stroke="{c}" stroke-width="1.5" stroke-dasharray="5,3" marker-end="url(#a-{g["title"]})"/>')
    lines.append(f'<circle cx="{cc}" cy="{A_Y1}" r="4" fill="{c}" stroke="#fff" stroke-width="1.5"/>')

lines.append('</svg>')

with open(svg_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print(f'SVG: {svg_path}')