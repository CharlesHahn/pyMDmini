#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""力场 / 拓扑 / 坐标 — 三柱对比图（信息充实版）"""

import os

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
svg_path = os.path.join(output_dir, 'md_ff_topo_coord.svg')

CW = 1260
CH = 420

COLUMNS = [
    {
        'icon': '📍', 'title': '坐标 (Coordinates)',
        'color': '#2563eb', 'bg': '#eff6ff', 'bd': '#bfdbfe',
        'slogan': '"原子在哪里？"',
        'items': [
            '三维坐标 (x, y, z) — 每个原子的空间位置',
            '原子编号与名称、残基名称与编号',
            '速度信息 (初始模拟时按 Maxwell 分布生成)',
            '盒子大小与形状 (周期性边界条件)',
        ],
        'more': ['不包含键连信息 ❌', '不包含力场参数 ❌'],
        'files': '.gro (GROMACS) · .pdb (标准) · .xyz (纯坐标)',
        'extra': '轨迹文件 (.xtc / .trr) 记录每一帧坐标随时间变化',
    },
    {
        'icon': '🧩', 'title': '拓扑 (Topology)',
        'color': '#7c3aed', 'bg': '#f5f3ff', 'bd': '#ddd6fe',
        'slogan': '"原子和谁连？"',
        'items': [
            '原子列表：原子类型、名称、电荷 q、质量 m',
            '键连关系 [bonds] — 哪些原子间有化学键',
            '键角 [angles] — 哪三个原子构成角度',
            '二面角 [dihedrals] — 哪四个原子构成扭转',
        ],
        'more': ['不包含三维坐标 ❌', '不包含力场参数值 ❌'],
        'files': '.top (主拓扑) · .itp (独立拓扑) · .rtp (残基库)',
        'extra': '由 pdb2gmx 读取 *.rtp 残基数据库自动构建',
    },
    {
        'icon': '⚙️', 'title': '力场 (Force Field)',
        'color': '#ea580c', 'bg': '#fff7ed', 'bd': '#fed7aa',
        'slogan': '"原子间力怎么算？"',
        'items': [
            '势能函数 V(r) = V(成键) + V(非键)',
            '键伸缩 (kr, r₀) / 键角 (kθ, θ₀) / 二面角 (kφ, n, δ)',
            'LJ 非键 (σ, ε) + 静电 (qᵢqⱼ/4πε₀r)',
            '原子类型定义 / 不同原子间的组合规则',
        ],
        'more': ['不包含原子坐标 ❌', '不包含特定分子拓扑 ❌'],
        'files': 'forcefield.itp · ffnonbonded.itp · ffbonded.itp',
        'extra': '主流力场：AMBER ff14SB / CHARMM36m / OPLS-AA / GROMOS 54A7',
    },
]

COLS = 3
CW2 = 370
CGAP = 30
total_w = COLS * CW2 + (COLS - 1) * CGAP
start_x = (CW - total_w) // 2
COL_X = [start_x + i * (CW2 + CGAP) for i in range(COLS)]

TOP_Y = 48
HDR_H = 36
card_h = 340

lines = []
lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 {CW} {CH}">')
lines.append('<style>')
lines.append('  text { font-family: "Helvetica Neue", Arial, "PingFang SC", "Microsoft YaHei", "SimHei", sans-serif; }')
lines.append('  .title  { font-size: 24px; font-weight: 700; fill: #111827; }')
lines.append('  .hdr    { font-size: 15px; font-weight: 600; fill: #ffffff; }')
lines.append('  .slogan { font-size: 13px; font-weight: 500; fill: #374151; }')
lines.append('  .item   { font-size: 12px; fill: #374151; }')
lines.append('  .seclbl { font-size: 11px; fill: #9ca3af; letter-spacing: 1px; }')
lines.append('  .file   { font-size: 11px; fill: #6b7280; }')
lines.append('  .xitem  { font-size: 11px; fill: #9ca3af; }')
lines.append('</style>')

lines.append(f'<rect width="{CW}" height="{CH}" fill="#ffffff"/>')
lines.append(f'<text x="{CW // 2}" y="32" class="title" text-anchor="middle">分子动力学模拟的三要素</text>')

for i, col in enumerate(COLUMNS):
    cx = COL_X[i]
    c = col['color']; bg = col['bg']; bd = col['bd']

    lines.append(f'<rect x="{cx}" y="{TOP_Y}" width="{CW2}" height="{card_h}" rx="10" fill="{bg}" stroke="{bd}" stroke-width="1.5"/>')

    # Header
    lines.append(f'<rect x="{cx}" y="{TOP_Y}" width="{CW2}" height="{HDR_H}" rx="10" fill="{c}"/>')
    lines.append(f'<rect x="{cx}" y="{TOP_Y + HDR_H - 6}" width="{CW2}" height="6" fill="{c}"/>')
    lines.append(f'<text x="{cx + CW2 // 2}" y="{TOP_Y + 23}" class="hdr" text-anchor="middle">{col["icon"]}  {col["title"]}</text>')

    # Slogan badge
    sl_y = TOP_Y + 50
    lines.append(f'<rect x="{cx + 14}" y="{sl_y}" width="{CW2 - 28}" height="26" rx="6" fill="#ffffff" stroke="{c}" stroke-width="1" opacity="0.85"/>')
    lines.append(f'<text x="{cx + CW2 // 2}" y="{sl_y + 18}" class="slogan" text-anchor="middle">{col["slogan"]}</text>')

    # Items
    item_y = sl_y + 42
    lines.append(f'<text x="{cx + 14}" y="{item_y}" class="seclbl">包含信息</text>')
    item_y += 20
    for item in col['items']:
        lines.append(f'<text x="{cx + 14}" y="{item_y}" class="item">▸ {item}</text>')
        item_y += 20

    # Not contain
    for xitem in col['more']:
        lines.append(f'<text x="{cx + 14}" y="{item_y}" class="xitem">{xitem}</text>')
        item_y += 18

    # Files
    lines.append(f'<text x="{cx + 14}" y="{item_y + 6}" class="seclbl">常见文件</text>')
    lines.append(f'<text x="{cx + 14}" y="{item_y + 24}" class="file">{col["files"]}</text>')

    # Extra info
    lines.append(f'<text x="{cx + 14}" y="{item_y + 44}" class="file">{col["extra"]}</text>')

lines.append('</svg>')

with open(svg_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print(f'SVG: {svg_path}')