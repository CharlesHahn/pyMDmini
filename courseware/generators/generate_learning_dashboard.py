#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""MD 学习资源仪表盘 — 紧凑去星版"""

import os

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
svg_path = os.path.join(output_dir, 'md_learning_dashboard.svg')

CW = 1200
CH = 440

BLOCKS = [
    {
        'icon': '📚', 'title': '经典教材',
        'color': '#2563eb', 'bg': '#eff6ff', 'bd': '#bfdbfe',
        'items': [
            'Frenkel &amp; Smit — Understanding Molecular Simulation',
            'Leach — Molecular Modelling: Principles and Applications',
            'Allen &amp; Tildesley — Computer Simulation of Liquids',
            'Rapaport — The Art of Molecular Dynamics Simulation',
        ],
    },
    {
        'icon': '💻', 'title': '在线教程',
        'color': '#059669', 'bg': '#ecfdf5', 'bd': '#a7f3d0',
        'items': [
            'mdtutorials.com — Justin Lemkul GROMACS 教程',
            'tutorials.gromacs.org — 官方教程平台',
            'plumed-tutorials.org — PLUMED 官方教程',
            'charmm-gui.org — 交互式体系构建教程',
        ],
    },
    {
        'icon': '📺', 'title': '视频课程',
        'color': '#7c3aed', 'bg': '#f5f3ff', 'bd': '#ddd6fe',
        'items': [
            'Dr. H. Ismail — GROMACS 系列实操教程',
            'Justin Lemkul — GROMACS 轨迹分析教程',
            'BioExcel CoE — HPC 分子模拟优化',
            'D. E. Shaw Research — 前沿成果展示',
        ],
    },
    {
        'icon': '🌐', 'title': '社区论坛',
        'color': '#ea580c', 'bg': '#fff7ed', 'bd': '#fed7aa',
        'items': [
            'GROMACS 邮件列表 — 官方技术社区',
            'AMBER 邮件列表 — 力场开发讨论',
            'Matter Modeling Stack Exchange — Q&amp;A',
            '计算化学公社 (bbs.keinsci.com) — 中文',
        ],
    },
    {
        'icon': '🏫', 'title': '培训项目',
        'color': '#dc2626', 'bg': '#fef2f2', 'bd': '#fecaca',
        'items': [
            'BioExcel Summer School — HPC 分子模拟',
            'CECAM School — 专题 MD 方法培训',
            'PLUMED Masterclass — 年度增强采样在线课',
            'AMBER Workshop — 年度使用培训',
        ],
    },
    {
        'icon': '📄', 'title': '科研论文',
        'color': '#0d9488', 'bg': '#f0fdfa', 'bd': '#ccfbf1',
        'items': [
            'Hollingsworth &amp; Dror (2018) — Neuron MD 综述',
            'Gapsys et al. (2024) — Exascale 时代全景',
            'Dror et al. (2012) — 计算显微镜概念',
            'Lindorff-Larsen et al. (2011) — 12 蛋白折叠',
        ],
    },
]

# ── Layout ───────────────────────────────────────────────────
COLS = 3
ROWS = 2
BW = 375
BH = 165
BGAP_X = 20
BGAP_Y = 16
HDR_H = 30

total_w = COLS * BW + (COLS - 1) * BGAP_X
start_x = (CW - total_w) // 2
start_y = 58

ITEM_Y_START = 50
ITEM_H = 26

lines = []
lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 {CW} {CH}">')
lines.append('<style>')
lines.append('  text { font-family: "Helvetica Neue", Arial, "PingFang SC", "Microsoft YaHei", "SimHei", sans-serif; }')
lines.append('  .title  { font-size: 22px; font-weight: 700; fill: #111827; }')
lines.append('  .hdr    { font-size: 14px; font-weight: 600; fill: #ffffff; }')
lines.append('  .name   { font-size: 13px; fill: #374151; }')
lines.append('</style>')

lines.append(f'<rect width="{CW}" height="{CH}" fill="#ffffff"/>')
lines.append(f'<text x="{CW // 2}" y="32" class="title" text-anchor="middle">MD 学习资源仪表盘</text>')

for idx, b in enumerate(BLOCKS):
    row = idx // COLS
    col = idx % COLS
    bx = start_x + col * (BW + BGAP_X)
    by = start_y + row * (BH + BGAP_Y)
    c = b['color']; bg = b['bg']; bd = b['bd']

    # Body
    lines.append(f'<rect x="{bx}" y="{by}" width="{BW}" height="{BH}" rx="8" fill="{bg}" stroke="{bd}" stroke-width="1.5"/>')

    # Header
    lines.append(f'<rect x="{bx}" y="{by}" width="{BW}" height="{HDR_H}" rx="8" fill="{c}"/>')
    lines.append(f'<rect x="{bx}" y="{by + HDR_H - 6}" width="{BW}" height="6" fill="{c}"/>')
    lines.append(f'<text x="{bx + 12}" y="{by + 21}" class="hdr">{b["icon"]}  {b["title"]}</text>')

    # Items
    for i, name in enumerate(b['items']):
        iy = by + ITEM_Y_START + i * ITEM_H
        lines.append(f'<text x="{bx + 14}" y="{iy}" class="name">{name}</text>')

lines.append('</svg>')

with open(svg_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print(f'SVG: {svg_path}')