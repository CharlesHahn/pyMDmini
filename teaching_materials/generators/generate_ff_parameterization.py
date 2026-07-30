#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""力场参数化 — 四列水平流程（从左到右）"""

import os, subprocess

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
svg_path = os.path.join(output_dir, 'ff_parameterization.svg')

# ── Card data ─────────────────────────────────────────────────
CARDS = [
    {
        'title': '原子类型',
        'sub': 'Atom Type',
        'color': '#7c3aed', 'bg': '#f5f3ff', 'bd': '#ddd6fe',
        'lines': [
            ('CT', 'sp³ 碳', 'r₀=0.153'),
            ('CA', '芳香碳', 'r₀=0.140'),
            ('C',  '羰基碳', 'r₀=0.153'),
        ],
        'footer': '同元素，不同化学环境 → 不同参数',
    },
    {
        'title': '参数化流程',
        'sub': 'QM → MM 三步走',
        'color': '#2563eb', 'bg': '#f0f7ff', 'bd': '#bfdbfe',
        'lines': [
            ('①', 'QM 扫描势能面'),
            ('②', '拟合 MM 参数'),
            ('③', '新数据验证'),
        ],
        'footer': 'QM 数据主导，实验验证',
    },
    {
        'title': '二面角拟合',
        'sub': '核心难点',
        'color': '#ea580c', 'bg': '#fff7ed', 'bd': '#fed7aa',
        'lines': [
            ('QM', 'E_QM(φ) 目标曲线'),
            ('↕', '调 k, n, δ'),
            ('MM', 'E_MM(φ) ≈ E_QM(φ)'),
        ],
        'footer': '成键 + 1-4非键 + 静电耦合',
    },
    {
        'title': '四大力场对比',
        'sub': 'AMBER / CHARMM / OPLS / GROMOS',
        'color': '#059669', 'bg': '#ecfdf5', 'bd': '#a7f3d0',
        'lines': [
            ('AMBER',  'QM 气相数据'),
            ('CHARMM', 'QM + 晶体 + 液态'),
            ('OPLS',   '侧重液态性质'),
            ('GROMOS', '实验数据为主'),
        ],
        'footer': '不同策略，各有侧重',
    },
]

# ── Layout ────────────────────────────────────────────────────
CW, CH = 960, 440
n = 4
CW_card = 215
CH_card = 290
GAP = 16
total_w = n * CW_card + (n - 1) * GAP
col_x = [(CW - total_w) // 2 + i * (CW_card + GAP) for i in range(n)]
row_y = (CH - CH_card) // 2
HDR = 42
PAD = 14

# ── Build SVG ─────────────────────────────────────────────────
lines = []
lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CW} {CH}">')
lines.append('<style>')
lines.append('  text { font-family: "Helvetica Neue", Helvetica, Arial, "PingFang SC", "Microsoft YaHei", "SimHei", "Noto Sans CJK SC", sans-serif; }')
lines.append('  .title  { font-size: 14px; font-weight: 700; fill: #ffffff; }')
lines.append('  .sub    { font-size: 9px;  fill: #ffffff; opacity: 0.8; }')
lines.append('  .key    { font-size: 12px; font-weight: 700; fill: #1f2937; }')
lines.append('  .val    { font-size: 10px; font-weight: 500; fill: #4b5563; }')
lines.append('  .footer { font-size: 10px; font-weight: 500; fill: #6b7280; }')
lines.append('</style>')
lines.append(f'<rect width="{CW}" height="{CH}" fill="#ffffff"/>')

for i, card in enumerate(CARDS):
    bx = col_x[i]
    by = row_y
    color = card['color']
    bg = card['bg']
    bd = card['bd']

    # Shadow
    lines.append(f'<rect x="{bx+2}" y="{by+2}" width="{CW_card}" height="{CH_card}" rx="8" fill="#00000006"/>')
    # Card body
    lines.append(f'<rect x="{bx}" y="{by}" width="{CW_card}" height="{CH_card}" rx="8" fill="{bg}" stroke="{bd}" stroke-width="1.5"/>')
    # Header
    lines.append(f'<rect x="{bx}" y="{by}" width="{CW_card}" height="{HDR}" rx="8" fill="{color}"/>')
    lines.append(f'<rect x="{bx}" y="{by+HDR-4}" width="{CW_card}" height="4" fill="{color}"/>')
    lines.append(f'<text x="{bx+PAD}" y="{by+19}" class="title">{card["title"]}</text>')
    lines.append(f'<text x="{bx+PAD}" y="{by+33}" class="sub">{card["sub"]}</text>')

    # Content lines
    y = by + HDR + 14
    if i == 0:  # 原子类型 — key + type + params
        for j, (key, desc, param) in enumerate(card['lines']):
            lines.append(f'<text x="{bx+PAD}" y="{y}" class="key">{key}</text>')
            lines.append(f'<text x="{bx+PAD+28}" y="{y}" class="val">{desc}</text>')
            lines.append(f'<text x="{bx+PAD+28}" y="{y+14}" class="val" fill="#9ca3af">{param}</text>')
            y += 30
    elif i == 1:  # 参数化流程 — numbered steps
        for j, (key, val) in enumerate(card['lines']):
            lines.append(f'<text x="{bx+PAD}" y="{y}" class="key">{key}</text>')
            lines.append(f'<text x="{bx+PAD+22}" y="{y}" class="val">{val}</text>')
            if j < 2:
                ay = y + 8
                ax = bx + PAD + 8
                lines.append(f'<line x1="{ax}" y1="{ay}" x2="{ax}" y2="{ay+10}" stroke="#9ca3af" stroke-width="1.2"/>')
                lines.append(f'<polygon points="{ax-3},{ay+10} {ax+3},{ay+10} {ax},{ay+14}" fill="#9ca3af"/>')
                y += 30
    elif i == 2:  # 二面角拟合 — QM/MM 对比
        for j, (key, val) in enumerate(card['lines']):
            if j == 0:
                lines.append(f'<rect x="{bx+PAD}" y="{y-10}" width="26" height="16" rx="2" fill="#2563eb" opacity="0.12"/>')
                lines.append(f'<text x="{bx+PAD+13}" y="{y+1}" class="key" text-anchor="middle" fill="#2563eb">{key}</text>')
            elif j == 1:
                lines.append(f'<text x="{bx+PAD+13}" y="{y+1}" class="key" text-anchor="middle" fill="#9ca3af">{key}</text>')
            elif j == 2:
                lines.append(f'<rect x="{bx+PAD}" y="{y-10}" width="26" height="16" rx="2" fill="#ea580c" opacity="0.12"/>')
                lines.append(f'<text x="{bx+PAD+13}" y="{y+1}" class="key" text-anchor="middle" fill="#ea580c">{key}</text>')
            lines.append(f'<text x="{bx+PAD+34}" y="{y+1}" class="val">{val}</text>')
            y += 28
    elif i == 3:  # 四大力场对比
        color_map = {'AMBER': '#2563eb', 'CHARMM': '#7c3aed', 'OPLS': '#ea580c', 'GROMOS': '#059669'}
        for j, (key, val) in enumerate(card['lines']):
            fc = color_map.get(key, '#6b7280')
            lines.append(f'<rect x="{bx+PAD}" y="{y-10}" width="44" height="16" rx="2" fill="{fc}" opacity="0.12"/>')
            lines.append(f'<text x="{bx+PAD+22}" y="{y+1}" class="key" text-anchor="middle" fill="{fc}">{key}</text>')
            lines.append(f'<text x="{bx+PAD+54}" y="{y+1}" class="val">{val}</text>')
            y += 22

    # Footer
    fy = by + CH_card - 14
    lines.append(f'<text x="{bx + CW_card // 2}" y="{fy}" class="footer" text-anchor="middle">{card["footer"]}</text>')

# ── Arrows between cards ──────────────────────────────────────
ay = row_y + CH_card // 2
for i in range(n - 1):
    x1 = col_x[i] + CW_card
    x2 = col_x[i + 1]
    lines.append(f'<line x1="{x1}" y1="{ay}" x2="{x2-8}" y2="{ay}" stroke="#9ca3af" stroke-width="1.5"/>')
    lines.append(f'<polygon points="{x2-8},{ay-5} {x2-8},{ay+5} {x2},{ay}" fill="#9ca3af"/>')

lines.append('</svg>')

with open(svg_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print(f'SVG: {svg_path}')

# ── Validate ──────────────────────────────────────────────────
SKILL_ROOT = '/home/hanyl/.claude/skills/fireworks-tech-graph'
result = subprocess.run([f'{SKILL_ROOT}/scripts/validate-svg.sh', svg_path],
                        capture_output=True, text=True, timeout=30)
print(result.stdout)
if result.returncode != 0:
    print('⚠ Validation warnings (non-blocking)')
else:
    print('✓ Validation passed')

try:
    import cairosvg
    png_path = svg_path.replace('.svg', '.png')
    cairosvg.svg2png(url=svg_path, write_to=png_path, dpi=150)
    print(f'PNG: {png_path}')
except Exception:
    print('PNG export skipped')