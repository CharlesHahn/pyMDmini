#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""MD应用全景图 — 从分子到细胞 · 刻度修正 + 文字换行"""

import os

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
svg_path = os.path.join(output_dir, 'md_application_landscape.svg')


def split_text(text, max_len=10):
    """Split text into lines, trying to break at a space."""
    if len(text) <= max_len:
        return [text]
    space_pos = text.rfind(' ', 0, max_len)
    if space_pos > 0:
        return [text[:space_pos], text[space_pos + 1:]]
    return [text[:max_len], text[max_len:]]


# ── Data ────────────────────────────────────────────────────
GROUPS = [
    {
        'icon': '🧬', 'title': '蛋白质折叠',
        'color': '#2563eb', 'bg': '#eff6ff', 'bd': '#bfdbfe',
        'scale': '10³~10⁵ 原子', 'time': 'μs~ms 级',
        'methods': ['长时间 MD 模拟', 'REMD / aMD 增强采样', 'Anton 专用机'],
        'cases': [('BPTI 毫秒级折叠', '2010'), ('12 蛋白折叠系统研究', '2011')],
        'scale_pos': 0.08,
    },
    {
        'icon': '💊', 'title': '药物设计',
        'color': '#059669', 'bg': '#ecfdf5', 'bd': '#a7f3d0',
        'scale': '10³~10⁶ 原子', 'time': 'μs 级',
        'methods': ['对接 + MD 验证', 'FEP 自由能计算', 'MM/PBSA 结合能'],
        'cases': [('达沙替尼 → Src 激酶', '2011'), ('伊马替尼 → Abl 激酶', '2023')],
        'scale_pos': 0.25,
    },
    {
        'icon': '🧫', 'title': 'GPCR/膜蛋白',
        'color': '#7c3aed', 'bg': '#f5f3ff', 'bd': '#ddd6fe',
        'scale': '10⁵~10⁶ 原子', 'time': 'μs 级',
        'methods': ['增强采样 MD', 'mwSuMD 模拟', '膜蛋白折叠分析'],
        'cases': [('GPCRmd 大规模数据集', '2025'), ('膜蛋白折叠机制', '2025')],
        'scale_pos': 0.42,
    },
    {
        'icon': '⚗️', 'title': '酶催化',
        'color': '#ea580c', 'bg': '#fff7ed', 'bd': '#fed7aa',
        'scale': '10⁴~10⁶ 原子', 'time': 'ns~μs',
        'methods': ['QM/MM 混合方法', 'MD + ML 集成', '过渡态分析'],
        'cases': [('理性酶设计', '2024'), ('AI 酶反应路径', '2025')],
        'scale_pos': 0.58,
    },
    {
        'icon': '🦠', 'title': '病毒模拟',
        'color': '#dc2626', 'bg': '#fef2f2', 'bd': '#fecaca',
        'scale': '10⁶~10⁷ 原子', 'time': 'μs 级',
        'methods': ['全原子 MD 模拟', '粗粒化 CG-MD', '基因组包装模拟'],
        'cases': [('HK97 完整病毒粒子', '2024'), ('MS2 噬菌体', '2025')],
        'scale_pos': 0.75,
    },
    {
        'icon': '🔬', 'title': '全细胞模拟',
        'color': '#0d9488', 'bg': '#f0fdfa', 'bd': '#ccfbf1',
        'scale': '10⁸~10⁹ 原子', 'time': 'ns~μs (CG)',
        'methods': ['CG-MD (Martini)', '整合建模', 'Bentopy 自动化工具'],
        'cases': [('JCVI-syn3A 最小细胞', '2023'), ('Bentopy 全自动建模', '2026')],
        'scale_pos': 0.92,
    },
]

# ── Layout ───────────────────────────────────────────────────
CW = 218                     # card width
CH = 355                     # card height
CGAP = 18                    # gap between cards
N = 6
total_w = N * CW + (N - 1) * CGAP
canvas_w = total_w + 2 * 61  # ≈ 1520
canvas_h = 580

start_x = (canvas_w - total_w) // 2
CX = [start_x + i * (CW + CGAP) for i in range(N)]

CARD_Y = 135
HDR_H = 44

# Card internal layout (relative to CARD_Y)
SCALE_Y = 64
TIME_Y = 90
METHOD_LABEL_Y = 116
M1_Y = 136
M2_Y = 158
M3_Y = 180
DIV_Y = 200
CASE_LABEL_Y = 216
C1_Y = 238
C2_Y = 272          # more gap for possible 2-line titles

# ── Build SVG ────────────────────────────────────────────────
lines = []
lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 {canvas_w} {canvas_h}">')
lines.append('<style>')
lines.append('  text { font-family: "Helvetica Neue", Arial, "PingFang SC", "Microsoft YaHei", "SimHei", sans-serif; }')
lines.append('  .title  { font-size: 26px; font-weight: 700; fill: #111827; }')
lines.append('  .sub    { font-size: 14px; fill: #6b7280; }')
lines.append('  .hdr    { font-size: 15px; font-weight: 600; fill: #ffffff; }')
lines.append('  .info   { font-size: 13px; fill: #4b5563; }')
lines.append('  .sec    { font-size: 11px; fill: #9ca3af; letter-spacing: 1px; }')
lines.append('  .mtd    { font-size: 13px; fill: #374151; }')
lines.append('  .case   { font-size: 13px; fill: #374151; }')
lines.append('  .yr     { font-size: 11px; font-weight: 600; fill: #ffffff; }')
lines.append('  .sl     { font-size: 12px; fill: #6b7280; }')
lines.append('</style>')

# ── Defs: multi-color gradient ──────────────────────────────
colors = [g['color'] for g in GROUPS]
lines.append('<defs>')
lines.append('  <linearGradient id="scale-grad" x1="0" y1="0" x2="1" y2="0">')
for i, col in enumerate(colors):
    pct = i / (N - 1) * 100
    lines.append(f'    <stop offset="{pct:.0f}%" stop-color="{col}"/>')
lines.append('  </linearGradient>')
lines.append('</defs>')

# ── Background ───────────────────────────────────────────────
lines.append(f'<rect width="{canvas_w}" height="{canvas_h}" fill="#ffffff"/>')

# ── Title ────────────────────────────────────────────────────
cx_title = canvas_w // 2
lines.append(f'<text x="{cx_title}" y="34" class="title" text-anchor="middle">MD 应用全景图：从分子到细胞</text>')
lines.append(f'<text x="{cx_title}" y="60" class="sub" text-anchor="middle">经典全原子 MD 模拟覆盖从单个蛋白质到完整细胞的多尺度体系</text>')

# ── Unified scale strip ──────────────────────────────────────
SB_Y = 78
SB_H = 8
SB_X1 = start_x + 20
SB_X2 = start_x + total_w - 20

# Colored gradient bar
lines.append(f'<rect x="{SB_X1}" y="{SB_Y}" width="{SB_X2 - SB_X1}" height="{SB_H}" rx="4" fill="url(#scale-grad)" opacity="0.8"/>')

# Scale markers — shifted inward so they connect to the gradient bar
scale_marks = [
    (CX[0] + CW // 4, '小分子/肽'),          # 115
    (CX[1] + CW // 2, '蛋白质'),              # 406
    (CX[2] + CW // 2, '蛋白复合物'),          # 642
    (CX[3] + CW // 2, '酶'),                  # 878
    (CX[4] + CW // 2, '病毒衣壳'),            # 1114
    (CX[5] + 3 * CW // 4, '全细胞'),          # 1404
]
for sx, slabel in scale_marks:
    tick_top = SB_Y + SB_H
    lines.append(f'<line x1="{sx}" y1="{tick_top}" x2="{sx}" y2="{tick_top + 10}" stroke="#9ca3af" stroke-width="1.5"/>')
    lines.append(f'<text x="{sx}" y="{tick_top + 24}" class="sl" text-anchor="middle">{slabel}</text>')

# ── Cards ────────────────────────────────────────────────────
for i, g in enumerate(GROUPS):
    cx = CX[i]
    cc = cx + CW // 2
    c = g['color']; bg = g['bg']; bd = g['bd']

    # Shadow + body
    lines.append(f'<rect x="{cx + 2}" y="{CARD_Y + 2}" width="{CW}" height="{CH}" rx="10" fill="#0000000a"/>')
    lines.append(f'<rect x="{cx}" y="{CARD_Y}" width="{CW}" height="{CH}" rx="10" fill="{bg}" stroke="{bd}" stroke-width="1.5"/>')

    # ── Header ───────────────────────────────────────────────
    lines.append(f'<rect x="{cx}" y="{CARD_Y}" width="{CW}" height="{HDR_H}" rx="10" fill="{c}"/>')
    lines.append(f'<rect x="{cx}" y="{CARD_Y + HDR_H - 10}" width="{CW}" height="10" fill="{c}"/>')
    lines.append(f'<text x="{cx + 12}" y="{CARD_Y + 28}" class="hdr">{g["icon"]}  {g["title"]}</text>')

    # ── Info rows ────────────────────────────────────────────
    lines.append(f'<text x="{cx + 14}" y="{CARD_Y + SCALE_Y}" class="info">📏 {g["scale"]}</text>')
    lines.append(f'<text x="{cx + 14}" y="{CARD_Y + TIME_Y}" class="info">⏱ {g["time"]}</text>')

    # ── Methods section ──────────────────────────────────────
    ml_y = CARD_Y + METHOD_LABEL_Y
    lines.append(f'<text x="{cx + 14}" y="{ml_y}" class="sec">主要方法</text>')
    lines.append(f'<line x1="{cx + 78}" y1="{ml_y - 3}" x2="{cx + CW - 14}" y2="{ml_y - 3}" stroke="{bd}" stroke-width="1" opacity="0.6"/>')

    for j, m in enumerate(g['methods']):
        my = [M1_Y, M2_Y, M3_Y][j]
        lines.append(f'<rect x="{cx + 14}" y="{CARD_Y + my - 9}" width="6" height="6" rx="1" fill="{c}" opacity="0.7"/>')
        lines.append(f'<text x="{cx + 26}" y="{CARD_Y + my}" class="mtd">{m}</text>')

    # ── Divider ──────────────────────────────────────────────
    dy = CARD_Y + DIV_Y
    lines.append(f'<line x1="{cx + 14}" y1="{dy}" x2="{cx + CW - 14}" y2="{dy}" stroke="{bd}" stroke-width="1" opacity="0.7"/>')

    # ── Cases section ────────────────────────────────────────
    cl_y = CARD_Y + CASE_LABEL_Y
    lines.append(f'<text x="{cx + 14}" y="{cl_y}" class="sec">标志性案例</text>')
    lines.append(f'<line x1="{cx + 90}" y1="{cl_y - 3}" x2="{cx + CW - 14}" y2="{cl_y - 3}" stroke="{bd}" stroke-width="1" opacity="0.6"/>')

    for j, (title, year) in enumerate(g['cases']):
        cy = [C1_Y, C2_Y][j]
        # Year badge
        yr_x = cx + 14
        yr_w = 34
        lines.append(f'<rect x="{yr_x}" y="{CARD_Y + cy - 10}" width="{yr_w}" height="18" rx="4" fill="{c}" opacity="0.9"/>')
        lines.append(f'<text x="{yr_x + yr_w // 2}" y="{CARD_Y + cy + 2}" class="yr" text-anchor="middle">{year}</text>')
        # Case title — wrap to 2 lines if needed
        ct_x = yr_x + yr_w + 8
        lines_split = split_text(title, max_len=10)
        for k, line in enumerate(lines_split):
            lines.append(f'<text x="{ct_x}" y="{CARD_Y + cy + 2 + k * 18}" class="case">{line}</text>')

    # ── Bottom scale indicator bar ───────────────────────────
    bar_y = CARD_Y + CH - 5
    bar_h = 5
    bar_w = CW - 24
    fill_w = max(8, int(bar_w * g['scale_pos']))
    lines.append(f'<rect x="{cx + 12}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="2.5" fill="{bd}" opacity="0.5"/>')
    lines.append(f'<rect x="{cx + 12}" y="{bar_y}" width="{fill_w}" height="{bar_h}" rx="2.5" fill="{c}"/>')

# ── Footer ───────────────────────────────────────────────────
footer_y = CARD_Y + CH + 28
lines.append(f'<text x="{canvas_w - 40}" y="{footer_y}" class="sec" text-anchor="end">体系规模 小 → 大</text>')

lines.append('</svg>')

with open(svg_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print(f'SVG: {svg_path}')