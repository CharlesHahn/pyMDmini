#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""NVE / NVT / NPT 系综对比图"""

import os

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
svg_path = os.path.join(output_dir, 'md_ensemble_comparison.svg')

CW = 1200
CH = 520

ENSEMBLES = [
    {
        'name': 'NVE 微正则系综',
        'color': '#2563eb', 'bg': '#eff6ff', 'bd': '#bfdbfe',
        'constant': 'N, V, E (能量)',
        'vary': 'P, T',
        'icon_text': '孤立系统',
        'thermostat': '❌ 不需要',
        'barostat': '❌ 不需要',
        'potential': '内能 U',
        'lab': '绝热密闭容器',
        'use': '检验能量守恒\n计算热导率',
        'mdp_tcoupl': 'no',
        'mdp_pcoupl': 'no',
        'typical': '~ps (短)',
    },
    {
        'name': 'NVT 正则系综',
        'color': '#ea580c', 'bg': '#fff7ed', 'bd': '#fed7aa',
        'constant': 'N, V, T (温度)',
        'vary': 'E, P',
        'icon_text': '热浴接触',
        'thermostat': '✅ Thermostat',
        'barostat': '❌ 不需要',
        'potential': '亥姆霍兹自由能 F',
        'lab': '恒温密闭容器',
        'use': '升温/降温\n体系密度已知\n膜蛋白(固定面积)',
        'mdp_tcoupl': 'v-rescale',
        'mdp_pcoupl': 'no',
        'typical': '~ns',
    },
    {
        'name': 'NPT 等温等压系综',
        'color': '#dc2626', 'bg': '#fef2f2', 'bd': '#fecaca',
        'constant': 'N, P, T (压力+温度)',
        'vary': 'E, V',
        'icon_text': '热浴+压浴',
        'thermostat': '✅ Thermostat',
        'barostat': '✅ Barostat',
        'potential': '吉布斯自由能 G',
        'lab': '开放烧杯(恒温恒压)',
        'use': '模拟真实实验条件\n密度需平衡\n相变/材料性质',
        'mdp_tcoupl': 'v-rescale',
        'mdp_pcoupl': 'Parrinello-Rahman',
        'typical': '~ns',
    },
]

# ── Layout ───────────────────────────────────────────────────
COLS = 3
CW2 = 340
CGAP = 30
total_w = COLS * CW2 + (COLS - 1) * CGAP
start_x = (CW - total_w) // 2
TOP_Y = 50

# Column positions
COL_X = [start_x + i * (CW2 + CGAP) for i in range(COLS)]

# Card internal layout
HDR_H = 36
SEC_Y = 50  # y relative to card top
SEC_H = 24

lines = []
lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 {CW} {CH}">')
lines.append('<style>')
lines.append('  text { font-family: "Helvetica Neue", Arial, "PingFang SC", "Microsoft YaHei", "SimHei", sans-serif; }')
lines.append('  .title  { font-size: 24px; font-weight: 700; fill: #111827; }')
lines.append('  .sub    { font-size: 13px; fill: #6b7280; }')
lines.append('  .hdr    { font-size: 14px; font-weight: 600; fill: #ffffff; }')
lines.append('  .sec    { font-size: 11px; fill: #9ca3af; letter-spacing: 1px; }')
lines.append('  .val    { font-size: 13px; fill: #374151; }')
lines.append('  .val-bold { font-size: 13px; font-weight: 600; fill: #111827; }')
lines.append('  .small  { font-size: 11px; fill: #6b7280; }')
lines.append('</style>')

lines.append(f'<rect width="{CW}" height="{CH}" fill="#ffffff"/>')
lines.append(f'<text x="{CW // 2}" y="32" class="title" text-anchor="middle">NVE / NVT / NPT 三系综对比</text>')

# ── Three columns ───────────────────────────────────────────
card_h = 350

for i, e in enumerate(ENSEMBLES):
    cx = COL_X[i]
    c = e['color']; bg = e['bg']; bd = e['bd']

    # Card body
    lines.append(f'<rect x="{cx}" y="{TOP_Y}" width="{CW2}" height="{card_h}" rx="10" fill="{bg}" stroke="{bd}" stroke-width="1.5"/>')

    # Header
    lines.append(f'<rect x="{cx}" y="{TOP_Y}" width="{CW2}" height="{HDR_H}" rx="10" fill="{c}"/>')
    lines.append(f'<rect x="{cx}" y="{TOP_Y + HDR_H - 6}" width="{CW2}" height="6" fill="{c}"/>')
    lines.append(f'<text x="{cx + CW2 // 2}" y="{TOP_Y + 23}" class="hdr" text-anchor="middle">{e["name"]}</text>')

    # Icon / constant badge
    ic_y = TOP_Y + SEC_Y + 4
    lines.append(f'<rect x="{cx + 10}" y="{ic_y}" width="{CW2 - 20}" height="36" rx="6" fill="#ffffff" stroke="{c}" stroke-width="1"/>')
    lines.append(f'<text x="{cx + CW2 // 2}" y="{ic_y + 16}" class="val-bold" text-anchor="middle">{e["icon_text"]}</text>')
    lines.append(f'<text x="{cx + CW2 // 2}" y="{ic_y + 31}" class="small" text-anchor="middle">恒定：{e["constant"]}</text>')

    # ── Attributes ──────────────────────────────────────────
    ay = ic_y + 56            # 20px gap after badge bottom
    attrs = [
        ('可变化', e["vary"]),
        ('恒温器', e["thermostat"]),
        ('恒压器', e["barostat"]),
        ('热力学势', e["potential"]),
        ('实验室类比', e["lab"]),
    ]
    for label, val in attrs:
        lines.append(f'<text x="{cx + 14}" y="{ay}" class="sec">{label}</text>')
        lines.append(f'<text x="{cx + CW2 - 14}" y="{ay}" class="val" text-anchor="end">{val}</text>')
        ay += 20

    # Divider
    lines.append(f'<line x1="{cx + 14}" y1="{ay}" x2="{cx + CW2 - 14}" y2="{ay}" stroke="{bd}" stroke-width="1" opacity="0.6"/>')
    ay += 8

    # Use case
    lines.append(f'<text x="{cx + 14}" y="{ay}" class="sec">适用场景</text>')
    ay += 20
    for line in e['use'].split('\n'):
        lines.append(f'<text x="{cx + 14}" y="{ay}" class="val">▸ {line}</text>')
        ay += 18

    # Typical time
    lines.append(f'<text x="{cx + 14}" y="{ay + 4}" class="sec">典型模拟时间</text>')
    lines.append(f'<text x="{cx + CW2 - 14}" y="{ay + 4}" class="val" text-anchor="end">{e["typical"]}</text>')

# ── MD workflow at bottom ───────────────────────────────────
WF_Y = TOP_Y + card_h + 20
WF_H = 58
lines.append(f'<rect x="{start_x}" y="{WF_Y}" width="{total_w}" height="{WF_H}" rx="8" fill="#f9fafb" stroke="#e5e7eb" stroke-width="1"/>')

# Flow steps
steps = [
    ('初始结构', 'PDB', '#9ca3af'),
    ('能量最小化', 'NVE-like', '#2563eb'),
    ('NVT 升温', 'Thermostat', '#ea580c'),
    ('NPT 平衡', 'T+Barostat', '#dc2626'),
    ('生产模拟', 'NPT/NVT', '#059669'),
]

step_w = total_w // len(steps)
for i, (sname, sdesc, sc) in enumerate(steps):
    sx = start_x + i * step_w
    scx = sx + step_w // 2

    # Step name
    lines.append(f'<text x="{scx}" y="{WF_Y + 20}" class="val-bold" text-anchor="middle" fill="{sc}">{sname}</text>')
    lines.append(f'<text x="{scx}" y="{WF_Y + 40}" class="small" text-anchor="middle">{sdesc}</text>')

    # Arrow between steps
    if i < len(steps) - 1:
        ax1 = sx + step_w - 5
        ax2 = sx + step_w + 5
        lines.append(f'<line x1="{ax1}" y1="{WF_Y + 22}" x2="{ax2}" y2="{WF_Y + 22}" stroke="#d1d5db" stroke-width="1.5" marker-end="url(#a)"/>')

# Arrow marker
lines.append('<defs>')
lines.append('<marker id="a" markerWidth="8" markerHeight="6" refX="6" refY="3" orient="auto">')
lines.append('  <polygon points="0 0, 8 3, 0 6" fill="#d1d5db"/>')
lines.append('</marker>')
lines.append('</defs>')

lines.append('</svg>')

with open(svg_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print(f'SVG: {svg_path}')