#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""MD 工具四层生态全景图 — 紧凑版（2行/层）"""

import os

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
svg_path = os.path.join(output_dir, 'md_tools_landscape.svg')

# ── Data ────────────────────────────────────────────────────
LAYERS = [
    {
        'num': '④', 'icon': '📊', 'title': '分析工具',
        'subtitle': '轨迹分析与可视化',
        'color': '#ea580c', 'bg': '#fff7ed', 'bd': '#fed7aa',
        'tools': [
            ['VMD', 'PyMOL', 'ChimeraX', 'Mol*', 'MDAnalysis', 'MDTraj'],
            ['Bio3D', 'PLIP', 'gmx_MMPBSA', 'ProLIF', 'PyReweighting', 'DuIvyTools'],
        ],
    },
    {
        'num': '③', 'icon': '⚡', 'title': '增强采样与高级方法',
        'subtitle': '突破时间尺度限制',
        'color': '#7c3aed', 'bg': '#f5f3ff', 'bd': '#ddd6fe',
        'tools': [
            ['PLUMED', 'Colvars', 'SSAGES', 'MetaD', 'OPES'],
            ['REMD', 'aMD', 'PyEMMA', 'HTMD', 'MSMBuilder'],
        ],
    },
    {
        'num': '②', 'icon': '🔧', 'title': '建模与系统准备',
        'subtitle': '从 PDB 到可模拟体系',
        'color': '#059669', 'bg': '#ecfdf5', 'bd': '#a7f3d0',
        'tools': [
            ['CHARMM-GUI', 'AmberTools', 'PDBFixer', 'pdb2gmx', 'tleap', 'CGenFF'],
            ['GAFF', 'ACPYPE', 'PROPKA', 'H++', 'PDB2PQR', 'OpenFF'],
        ],
    },
    {
        'num': '①', 'icon': '⚙️', 'title': '模拟引擎',
        'subtitle': '核心计算引擎',
        'color': '#2563eb', 'bg': '#eff6ff', 'bd': '#bfdbfe',
        'tools': [
            ['GROMACS', 'AMBER', 'NAMD', 'CHARMM', 'OpenMM', 'Desmond'],
            ['LAMMPS', 'CP2K', 'Tinker', 'GROMOS', 'GENESIS'],
        ],
    },
]

# ── Layout ───────────────────────────────────────────────────
CW = 1200
CH = 580
BW = 1100
BX = 50
BH = 100                    # band height (compressed)
LABEL_W = 155
TOOL_X = BX + LABEL_W
TOOL_W = BW - LABEL_W - 10

pill_w = 110
pill_h = 28
pill_gap = 10

# Band Y positions
BAND_YS = [80, 196, 312, 428]  # ④ ③ ② ①

# 2 rows per band
ROW_YS = [18, 56]

# Footer
FOOTER_Y = 548

# ── Helper ───────────────────────────────────────────────────
def pill_xs(n):
    total = n * pill_w + (n - 1) * pill_gap
    start = TOOL_X + (TOOL_W - total) // 2
    return [start + i * (pill_w + pill_gap) for i in range(n)]

# ── Build SVG ────────────────────────────────────────────────
lines = []
lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 {CW} {CH}">')
lines.append('<style>')
lines.append('  text { font-family: "Helvetica Neue", Arial, "PingFang SC", "Microsoft YaHei", "SimHei", sans-serif; }')
lines.append('  .title  { font-size: 24px; font-weight: 700; fill: #111827; }')
lines.append('  .sub    { font-size: 13px; fill: #6b7280; }')
lines.append('  .lnum   { font-size: 18px; font-weight: 700; }')
lines.append('  .ltitle { font-size: 14px; font-weight: 600; fill: #111827; }')
lines.append('  .lsub   { font-size: 11px; fill: #6b7280; }')
lines.append('  .pill   { font-size: 12px; font-weight: 500; fill: #374151; }')
lines.append('  .fw     { font-size: 12px; fill: #6b7280; }')
lines.append('</style>')

# ── Background ───────────────────────────────────────────────
lines.append(f'<rect width="{CW}" height="{CH}" fill="#ffffff"/>')

# ── Title ────────────────────────────────────────────────────
lines.append(f'<text x="60" y="30" class="title">MD 工具生态全景图</text>')
lines.append(f'<text x="60" y="52" class="sub">四层架构：从模拟引擎到分析工具</text>')

# ── Bands ────────────────────────────────────────────────────
for band_y, layer in zip(BAND_YS, LAYERS):
    c = layer['color']; bg = layer['bg']; bd = layer['bd']

    # Band background
    lines.append(f'<rect x="{BX}" y="{band_y}" width="{BW}" height="{BH}" rx="10" fill="{bg}" stroke="{bd}" stroke-width="1.5"/>')

    # Left colored accent bar
    lines.append(f'<rect x="{BX}" y="{band_y}" width="6" height="{BH}" rx="3" fill="{c}"/>')

    # ── Left label area ──────────────────────────────────────
    lx = BX + 18
    lines.append(f'<text x="{lx}" y="{band_y + 24}" class="lnum" fill="{c}">{layer["num"]}</text>')
    lines.append(f'<text x="{lx + 34}" y="{band_y + 24}" class="ltitle">{layer["icon"]} {layer["title"]}</text>')
    lines.append(f'<text x="{lx}" y="{band_y + 46}" class="lsub">{layer["subtitle"]}</text>')

    # Separator line
    sep_x = BX + LABEL_W - 8
    lines.append(f'<line x1="{sep_x}" y1="{band_y + 10}" x2="{sep_x}" y2="{band_y + BH - 10}" stroke="{bd}" stroke-width="1" opacity="0.6"/>')

    # ── Tool pills ───────────────────────────────────────────
    for row_i, tools in enumerate(layer['tools']):
        ry = band_y + ROW_YS[row_i]
        xs = pill_xs(len(tools))
        for xi, tool_name in zip(xs, tools):
            lines.append(f'<rect x="{xi}" y="{ry}" width="{pill_w}" height="{pill_h}" rx="14" fill="#ffffff" stroke="{c}" stroke-width="1.2" opacity="0.9"/>')
            tx = xi + pill_w // 2
            ty = ry + pill_h // 2 + 4
            lines.append(f'<text x="{tx}" y="{ty}" class="pill" fill="{c}" text-anchor="middle">{tool_name}</text>')

# ── Footer: force field overview ─────────────────────────────
ff_text = '力场体系：AMBER · CHARMM · OPLS · GROMOS · GAFF · CGenFF · Martini 3 · ANI · MACE · AMOEBA'
lines.append(f'<rect x="{BX}" y="{FOOTER_Y}" width="{BW}" height="22" rx="6" fill="#f9fafb" stroke="#e5e7eb" stroke-width="1"/>')
lines.append(f'<text x="{BX + 12}" y="{FOOTER_Y + 15}" class="fw">🔬 {ff_text}</text>')

lines.append('</svg>')

with open(svg_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print(f'SVG: {svg_path}')