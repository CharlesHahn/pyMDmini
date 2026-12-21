#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""MD 单步循环流程图 — 箭头居中 + 卡片自适应高度"""

import os

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
svg_path = os.path.join(output_dir, 'md_single_step_loop_flowchart.svg')

CW = 860
CH = 740

# ── Colors ───────────────────────────────────────────────────
C_INIT  = '#2563eb'; BG_INIT  = '#f0f4ff'
C_FORCE = '#059669'; BG_FORCE = '#ecfdf5'
C_PROP  = '#7c3aed'; BG_PROP  = '#f5f3ff'
C_STORE = '#ea580c'; BG_STORE = '#fff7ed'
C_DEC   = '#dc2626'; BG_DEC   = '#fef2f2'
C_ANAL  = '#0d9488'; BG_ANAL  = '#f0fdfa'

# ── Left column ─────────────────────────────────────────────
LX = 40
LW = 280

STEPS = [
    {'y': 90,  'h': 42, 'label': '初始化系统 (Initialize)', 'color': C_INIT,  'bg': BG_INIT},
    {'y': 168, 'h': 42, 'label': '计算力 (Compute forces)', 'color': C_FORCE, 'bg': BG_FORCE},
    {'y': 246, 'h': 42, 'label': '更新位置与速度',         'color': C_PROP,  'bg': BG_PROP},
    {'y': 324, 'h': 42, 'label': '输出数据 (Write out)',   'color': C_STORE, 'bg': BG_STORE},
    {'y': 408, 'h': 56, 'label': '是否最后一步？',         'color': C_DEC,   'bg': BG_DEC,   'shape': 'diamond'},
    {'y': 540, 'h': 42, 'label': '分析数据 (Analyze)',     'color': C_ANAL,  'bg': BG_ANAL},
]

# ── Middle column ────────────────────────────────────────────
MX = 400
MW = 420

DETAILS = [
    {'y': 72,  'title': '初始化',     'items': ['读取或生成初始坐标 (PDB / .gro)', '按 Maxwell-Boltzmann 分布生成速度', '将初始状态保存在内存中'], 'color': C_INIT},
    {'y': 158, 'title': '力的计算',   'items': ['邻域搜索：Verlet 列表 / 元胞链表', '计算成键项 (键/角/二面角) + 非键项 (LJ/库仑)'], 'color': C_FORCE},
    {'y': 236, 'title': '时间积分',   'items': ['Velocity-Verlet 或 Leapfrog 积分器，步长 dt', '根据需要施加恒温器 / 恒压器'], 'color': C_PROP},
    {'y': 314, 'title': '数据输出',   'items': ['按指定间隔保存坐标（和速度）', '输出格式：.xtc (压缩) / .trr (全精度) / .gro'], 'color': C_STORE},
    {'y': 396, 'title': '收敛判断',   'items': ['检查基本量：温度、压力、总能量', '监测结构指标：RMSD、Rg、SASA、氢键', '若未收敛 → 继续 MD 循环'], 'color': C_DEC},
    {'y': 530, 'title': '后处理分析', 'items': ['计算高级量：关联函数、扩散系数', '分析序参数、自由能面等'], 'color': C_ANAL},
]

# Compute card heights dynamically
TITLE_H = 20
ITEM_H = 18
PAD_BOT = 8
for d in DETAILS:
    d['h'] = TITLE_H + len(d['items']) * ITEM_H + PAD_BOT

# ── Build SVG ────────────────────────────────────────────────
lines = []
lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 {CW} {CH}">')
lines.append('<style>')
lines.append('  text { font-family: "Helvetica Neue", Arial, "PingFang SC", "Microsoft YaHei", "SimHei", sans-serif; }')
lines.append('  .title  { font-size: 22px; font-weight: 700; fill: #111827; }')
lines.append('  .colh   { font-size: 14px; font-weight: 600; fill: #374151; letter-spacing: 1px; }')
lines.append('  .slabel { font-size: 13px; font-weight: 600; fill: #1f2937; }')
lines.append('  .dtit   { font-size: 13px; font-weight: 600; fill: #111827; }')
lines.append('  .ditem  { font-size: 12px; fill: #4b5563; }')
lines.append('  .yn     { font-size: 12px; font-weight: 600; fill: #059669; }')
lines.append('  .no     { font-size: 12px; font-weight: 600; fill: #dc2626; }')
lines.append('</style>')

lines.append(f'<rect width="{CW}" height="{CH}" fill="#ffffff"/>')
lines.append(f'<text x="{CW // 2}" y="32" class="title" text-anchor="middle">MD 单步循环流程</text>')
lines.append(f'<text x="{LX + LW // 2}" y="68" class="colh" text-anchor="middle">基本流程</text>')
lines.append(f'<text x="{MX + MW // 2}" y="68" class="colh" text-anchor="middle">详细说明</text>')

# ── Defs ────────────────────────────────────────────────────
lines.append('<defs>')
lines.append('<marker id="a-right" markerWidth="10" markerHeight="8" refX="10" refY="4" orient="auto" markerUnits="userSpaceOnUse">')
lines.append('  <polygon points="0 0, 0 8, 10 4" fill="#dc2626"/>')
lines.append('</marker>')
lines.append('</defs>')

# ── Left column boxes ───────────────────────────────────────
for s in STEPS:
    bx = LX
    by = s['y']
    bw = LW
    bh = s['h']
    c = s['color']; bg = s['bg']

    if s.get('shape') == 'diamond':
        cx = bx + bw // 2
        cy = by + bh // 2
        points = f'{cx},{by} {bx + bw},{cy} {cx},{by + bh} {bx},{cy}'
        lines.append(f'<polygon points="{points}" fill="{bg}" stroke="{c}" stroke-width="1.5"/>')
        lines.append(f'<text x="{cx}" y="{cy + 5}" class="slabel" text-anchor="middle">{s["label"]}</text>')
    else:
        lines.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="8" fill="{bg}" stroke="{c}" stroke-width="1.5"/>')
        lines.append(f'<text x="{bx + bw // 2}" y="{by + bh // 2 + 5}" class="slabel" text-anchor="middle">{s["label"]}</text>')

# ── Down arrows ─────────────────────────────────────────────
cx = LX + LW // 2
for i in range(4):
    y1 = STEPS[i]['y'] + STEPS[i]['h']
    y2 = STEPS[i+1]['y']
    arr_base = y2 - 12  # 10px triangle + 2px gap from target
    lines.append(f'<line x1="{cx}" y1="{y1}" x2="{cx}" y2="{arr_base}" stroke="#9ca3af" stroke-width="1.5"/>')
    lines.append(f'<polygon points="{cx-7},{arr_base} {cx+7},{arr_base} {cx},{y2-2}" fill="#9ca3af" stroke="#9ca3af" stroke-width="1"/>')

# ── Diamond ─────────────────────────────────────────────────
dec = STEPS[4]
dcx = LX + LW // 2
dcy = dec['y'] + dec['h'] // 2

# Yes → down
arr_base = STEPS[5]['y'] - 10  # 10px triangle, no gap
lines.append(f'<line x1="{dcx}" y1="{dcy + 28}" x2="{dcx}" y2="{arr_base}" stroke="#10b981" stroke-width="1.5"/>')
lines.append(f'<polygon points="{dcx-7},{arr_base} {dcx+7},{arr_base} {dcx},{STEPS[5]["y"]}" fill="#10b981" stroke="#10b981" stroke-width="1"/>')
lines.append(f'<text x="{dcx + 14}" y="{dcy + 40}" class="yn">是</text>')

# No → loop back from LEFT side into LEFT of "Compute forces"
loop_lx = LX - 20
cf_mid = STEPS[1]['y'] + STEPS[1]['h'] // 2

lines.append(f'<line x1="{LX}" y1="{dcy}" x2="{loop_lx}" y2="{dcy}" stroke="#dc2626" stroke-width="1.5"/>')
lines.append(f'<line x1="{loop_lx}" y1="{dcy}" x2="{loop_lx}" y2="{cf_mid}" stroke="#dc2626" stroke-width="1.5"/>')
lines.append(f'<line x1="{loop_lx}" y1="{cf_mid}" x2="{LX}" y2="{cf_mid}" stroke="#dc2626" stroke-width="1.5" marker-end="url(#a-right)"/>')
lines.append(f'<text x="-5" y="{dcy - 10}" class="no" text-anchor="end" font-size="13">否 / 继续循环</text>')

# ── Connection lines (left → middle) ────────────────────────
conn_lines = []
conns = [(0,0), (1,1), (2,2), (3,3), (5,5)]
for a, b in conns:
    s = STEPS[a]
    d = DETAILS[b]
    sx = LX + LW
    sy = s['y'] + s['h'] // 2
    conn_lines.append(f'<line x1="{sx}" y1="{sy}" x2="{MX}" y2="{sy}" stroke="#d1d5db" stroke-width="1" stroke-dasharray="3,2"/>')
lines.extend(conn_lines)

# ── Middle column: detail cards ──────────────────────────────
for d in DETAILS:
    bx = MX
    by = d['y']
    bw = MW
    bh = d['h']
    c = d['color']

    lines.append(f'<rect x="{bx + 1}" y="{by + 1}" width="{bw}" height="{bh}" rx="8" fill="#00000006"/>')
    lines.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="8" fill="#ffffff" stroke="{c}" stroke-width="1.2"/>')
    lines.append(f'<rect x="{bx}" y="{by + 6}" width="4" height="{bh - 12}" rx="2" fill="{c}"/>')
    lines.append(f'<text x="{bx + 18}" y="{by + 16}" class="dtit">{d["title"]}</text>')
    for j, item in enumerate(d['items']):
        iy = by + 32 + j * 18
        lines.append(f'<text x="{bx + 20}" y="{iy}" class="ditem">• {item}</text>')

lines.append('</svg>')

with open(svg_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print(f'SVG: {svg_path}')