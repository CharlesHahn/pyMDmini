#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""GROMACS 四大工程妥协 — 2×2 卡片（紧凑版，内部重排）"""

import os
import subprocess

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
svg_path = os.path.join(output_dir, 'gromacs_compromises.svg')

# ── Card data ─────────────────────────────────────────────────
CARDS = [
    {
        'title': '① 积分器步长',
        'sub': 'Integrator · Time Step',
        'color': '#2563eb', 'bg': '#f0f7ff', 'bd': '#bfdbfe',
        'ideal': '无限小步长，连续积分',
        'actual': '有限步长 Δt = 1–2 fs',
        'benefit': '计算在有限算力下可行',
        'cost': '离散化误差，能量漂移',
    },
    {
        'title': '② 截断 + 邻居列表',
        'sub': 'Cutoff · Verlet List',
        'color': '#ea580c', 'bg': '#fff7ed', 'bd': '#fed7aa',
        'ideal': '全空间 N² 对逐一计算',
        'actual': '截断半径 r_c，每 N 步重建',
        'benefit': 'O(N²) → O(N)，计算量大幅降低',
        'cost': '截断误差，小概率漏对',
    },
    {
        'title': '③ 键约束',
        'sub': 'LINCS · SHAKE · SETTLE',
        'color': '#7c3aed', 'bg': '#f5f3ff', 'bd': '#ddd6fe',
        'ideal': '键自由振动 (~3600 cm⁻¹)',
        'actual': '冻结键长，固定几何',
        'benefit': '步长 0.5→2 fs，速度 ×4',
        'cost': '丢失键振动信息',
    },
    {
        'title': '④ 恒温恒压',
        'sub': 'V-rescale · Parrinello-Rahman',
        'color': '#059669', 'bg': '#ecfdf5', 'bd': '#a7f3d0',
        'ideal': '自然热力学过程',
        'actual': '人工耦合算法控制 T / P',
        'benefit': '可模拟 NVT / NPT 系综',
        'cost': '非物理扰动，影响动力学',
    },
]

# ── Layout ────────────────────────────────────────────────────
CW, CH = 800, 480
CW_card = 370
CH_card = 210
GAP = 24
col_x = [(CW - 2 * CW_card - GAP) // 2,
         (CW - 2 * CW_card - GAP) // 2 + CW_card + GAP]
row_y = [(CH - 2 * CH_card - GAP) // 2,
         (CH - 2 * CH_card - GAP) // 2 + CH_card + GAP]
HDR = 40
PAD = 16

# ── Build SVG ─────────────────────────────────────────────────
lines = []
lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CW} {CH}">')
lines.append('<style>')
lines.append('  text { font-family: "Helvetica Neue", Helvetica, Arial, "PingFang SC", "Microsoft YaHei", "SimHei", "Noto Sans CJK SC", sans-serif; }')
lines.append('  .title  { font-size: 14px; font-weight: 700; fill: #ffffff; }')
lines.append('  .sub    { font-size: 9px;  fill: #ffffff; opacity: 0.8; }')
lines.append('  .lbl    { font-size: 10px; font-weight: 600; fill: #6b7280; }')
lines.append('  .desc   { font-size: 12px; font-weight: 500; fill: #111827; }')
lines.append('  .tag    { font-size: 10px; font-weight: 600; }')
lines.append('</style>')
lines.append(f'<rect width="{CW}" height="{CH}" fill="#ffffff"/>')

for i, card in enumerate(CARDS):
    c = i % 2
    r = i // 2
    bx = col_x[c]
    by = row_y[r]
    bw = CW_card
    bh = CH_card
    color = card['color']
    bg = card['bg']
    bd = card['bd']

    # Shadow
    lines.append(f'<rect x="{bx+2}" y="{by+2}" width="{bw}" height="{bh}" rx="8" fill="#00000006"/>')
    # Card body
    lines.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="8" fill="{bg}" stroke="{bd}" stroke-width="1.5"/>')
    # Header
    lines.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{HDR}" rx="8" fill="{color}"/>')
    lines.append(f'<rect x="{bx}" y="{by+HDR-4}" width="{bw}" height="4" fill="{color}"/>')
    lines.append(f'<text x="{bx+PAD}" y="{by+18}" class="title">{card["title"]}</text>')
    lines.append(f'<text x="{bx+PAD}" y="{by+32}" class="sub">{card["sub"]}</text>')

    # ── Content area: 210 - 40 = 170px ──────────────────────
    # 理想 (14px)
    y1 = by + HDR + 14
    lines.append(f'<rect x="{bx+PAD}" y="{y1-9}" width="26" height="16" rx="3" fill="#e5e7eb"/>')
    lines.append(f'<text x="{bx+PAD+13}" y="{y1+1}" class="lbl" text-anchor="middle">理想</text>')
    lines.append(f'<text x="{bx+PAD+34}" y="{y1+1}" class="desc">{card["ideal"]}</text>')

    # 箭头 (40px)
    y2 = by + HDR + 40
    ax = bx + PAD + 13
    lines.append(f'<line x1="{ax}" y1="{y2-2}" x2="{ax}" y2="{y2-10}" stroke="#9ca3af" stroke-width="1.5"/>')
    lines.append(f'<polygon points="{ax-3},{y2-10} {ax+3},{y2-10} {ax},{y2-15}" fill="#9ca3af"/>')

    # 实际 (66px)
    y3 = by + HDR + 66
    lines.append(f'<rect x="{bx+PAD}" y="{y3-9}" width="26" height="16" rx="3" fill="{color}" opacity="0.15"/>')
    lines.append(f'<text x="{bx+PAD+13}" y="{y3+1}" class="lbl" text-anchor="middle" fill="{color}">实际</text>')
    lines.append(f'<text x="{bx+PAD+34}" y="{y3+1}" class="desc">{card["actual"]}</text>')

    # 分隔线 (92px)
    y4 = by + HDR + 92
    lines.append(f'<line x1="{bx+PAD}" y1="{y4}" x2="{bx+bw-PAD}" y2="{y4}" stroke="#e5e7eb" stroke-width="1"/>')

    # 收益 (118px)
    y5 = by + HDR + 118
    lines.append(f'<rect x="{bx+PAD}" y="{y5-9}" width="26" height="16" rx="3" fill="#059669" opacity="0.12"/>')
    lines.append(f'<text x="{bx+PAD+13}" y="{y5+1}" class="tag" text-anchor="middle" fill="#059669">收益</text>')
    lines.append(f'<text x="{bx+PAD+34}" y="{y5+1}" class="desc" fill="#059669">{card["benefit"]}</text>')

    # 代价 (148px)
    y6 = by + HDR + 148
    lines.append(f'<rect x="{bx+PAD}" y="{y6-9}" width="26" height="16" rx="3" fill="#dc2626" opacity="0.12"/>')
    lines.append(f'<text x="{bx+PAD+13}" y="{y6+1}" class="tag" text-anchor="middle" fill="#dc2626">代价</text>')
    lines.append(f'<text x="{bx+PAD+34}" y="{y6+1}" class="desc" fill="#dc2626">{card["cost"]}</text>')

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

# ── Export PNG ────────────────────────────────────────────────
try:
    import cairosvg
    png_path = svg_path.replace('.svg', '.png')
    cairosvg.svg2png(url=svg_path, write_to=png_path, dpi=150)
    print(f'PNG: {png_path}')
except Exception:
    print('PNG export skipped')