#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""MD 学习资源全景 — 左右分栏辐射图 v2（防重叠）"""

import math, os

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
svg_path = os.path.join(output_dir, 'md_learning_resources.svg')

CX, CY = 620, 260
CENTER_R = 55

BRANCHES = [
    # ── Right side (3 branches, upper half) ──
    {
        'icon': '📚', 'title': '经典教材',
        'angle': 330, 'color': '#2563eb', 'bg': '#eff6ff', 'bd': '#bfdbfe',
        'resources': ['Frenkel &amp; Smit  ★★★★★', 'Allen &amp; Tildesley  ★★★★'],
        'side': 'right',
    },
    {
        'icon': '💻', 'title': '在线教程',
        'angle': 10, 'color': '#059669', 'bg': '#ecfdf5', 'bd': '#a7f3d0',
        'resources': ['mdtutorials.com  ★★★★★', 'GROMACS 官方教程  ★★★★'],
        'side': 'right',
    },
    {
        'icon': '📺', 'title': '视频课程',
        'angle': 50, 'color': '#7c3aed', 'bg': '#f5f3ff', 'bd': '#ddd6fe',
        'resources': ['Dr. H. Ismail  ★★★★★', 'Justin Lemkul  ★★★★★'],
        'side': 'right',
    },
    # ── Left side (3 branches, lower half) ──
    {
        'icon': '🌐', 'title': '社区论坛',
        'angle': 130, 'color': '#ea580c', 'bg': '#fff7ed', 'bd': '#fed7aa',
        'resources': ['GROMACS 邮件列表  ★★★★★', 'Matter Modeling SE  ★★★★'],
        'side': 'left',
    },
    {
        'icon': '🏫', 'title': '培训项目',
        'angle': 170, 'color': '#dc2626', 'bg': '#fef2f2', 'bd': '#fecaca',
        'resources': ['BioExcel Summer  ★★★★★', 'CECAM School  ★★★★'],
        'side': 'left',
    },
    {
        'icon': '📄', 'title': '科研论文',
        'angle': 210, 'color': '#0d9488', 'bg': '#f0fdfa', 'bd': '#ccfbf1',
        'resources': ['Hollingsworth &amp; Dror  ★★★★★', 'Gapsys et al. 2024  ★★★★'],
        'side': 'left',
    },
]

RES_R = [95, 140]
LINE_END = 155
LABEL_R = 175

def polar(cx, cy, r, deg):
    rad = math.radians(deg)
    return cx + r * math.cos(rad), cy - r * math.sin(rad)

lines = []
lines.append('<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 1240 520">')
lines.append('<style>')
lines.append('  text { font-family: "Helvetica Neue", Arial, "PingFang SC", "Microsoft YaHei", "SimHei", sans-serif; }')
lines.append('  .title  { font-size: 22px; font-weight: 700; fill: #111827; }')
lines.append('  .sub    { font-size: 13px; fill: #6b7280; }')
lines.append('  .ct     { font-size: 15px; font-weight: 700; fill: #111827; }')
lines.append('  .cs     { font-size: 12px; fill: #6b7280; }')
lines.append('  .lbl    { font-size: 13px; font-weight: 600; fill: #ffffff; }')
lines.append('  .res    { font-size: 12px; fill: #374151; }')
lines.append('</style>')

lines.append('<rect width="1240" height="520" fill="#ffffff"/>')
lines.append('<text x="620" y="30" class="title" text-anchor="middle">MD 学习资源全景</text>')
lines.append('<text x="620" y="52" class="sub" text-anchor="middle">六大资源类型 · 从入门到精通</text>')

for b in BRANCHES:
    c = b['color']
    a = b['angle']
    side = b['side']

    # Line
    sx, sy = polar(CX, CY, CENTER_R + 4, a)
    ex, ey = polar(CX, CY, LINE_END, a)
    lines.append(f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="{c}" stroke-width="2" opacity="0.35"/>')

    # Resources
    for i, res_text in enumerate(b['resources']):
        rr = RES_R[i]
        rx, ry = polar(CX, CY, rr, a)
        lines.append(f'<circle cx="{rx:.1f}" cy="{ry:.1f}" r="3.5" fill="{c}" opacity="0.7"/>')

        if side == 'right':
            tx = rx + 14
            anchor = 'start'
        else:
            tx = rx - 14
            anchor = 'end'

        lines.append(f'<text x="{tx:.1f}" y="{ry + 4}" class="res" text-anchor="{anchor}">{res_text}</text>')

    # Category label
    lbl_w = 120
    lbl_h = 30
    lx, ly = polar(CX, CY, LABEL_R, a)
    lx -= lbl_w // 2
    ly -= lbl_h // 2
    lines.append(f'<rect x="{lx:.1f}" y="{ly:.1f}" width="{lbl_w}" height="{lbl_h}" rx="15" fill="{c}"/>')
    lines.append(f'<text x="{lx + lbl_w // 2:.1f}" y="{ly + lbl_h // 2 + 5:.1f}" class="lbl" text-anchor="middle">{b["icon"]} {b["title"]}</text>')

# Center
lines.append(f'<circle cx="{CX + 2}" cy="{CY + 2}" r="{CENTER_R}" fill="#0000000a"/>')
lines.append(f'<circle cx="{CX}" cy="{CY}" r="{CENTER_R}" fill="#ffffff" stroke="#d1d5db" stroke-width="2"/>')
lines.append(f'<text x="{CX}" y="{CY - 8}" class="ct" text-anchor="middle">MD 学习</text>')
lines.append(f'<text x="{CX}" y="{CY + 14}" class="cs" text-anchor="middle">资源全景</text>')

lines.append('</svg>')

with open(svg_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print(f'SVG: {svg_path}')