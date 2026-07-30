#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""蓝色球体 + 表面随机黑色曲线 + 沿曲线 1000 个红色点"""

import os
import numpy as np
from scipy import interpolate
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
png_path = os.path.join(output_dir, 'phase_space_sphere.png')

# ── 球体表面网格 ──────────────────────────────────────────────
phi = np.linspace(0, 2 * np.pi, 60)
theta = np.linspace(0, np.pi, 60)
phi, theta = np.meshgrid(phi, theta)

r = 1.0
sx = r * np.sin(theta) * np.cos(phi)
sy = r * np.sin(theta) * np.sin(phi)
sz = r * np.cos(theta)

# ── 生成球面随机曲线（长路径）─────────────────────────────────
np.random.seed(42)
n_knots = 60

# 球面上随机游走：生成 knots 的 3D 坐标，再归一化到球面
angles = np.random.uniform(0, 2 * np.pi, n_knots + 1)
# 累积角度使曲线绕多圈
angles = np.cumsum(angles) * 0.5
# theta 随机游走
thetas = np.pi / 2 + np.cumsum(np.random.uniform(-0.5, 0.5, n_knots + 1))
thetas = np.clip(thetas, 0.05, np.pi - 0.05)

# 转 3D 坐标
xk = np.sin(thetas) * np.cos(angles)
yk = np.sin(thetas) * np.sin(angles)
zk = np.cos(thetas)

# 三次样条插值每个分量
tck_u = np.linspace(0, 1, n_knots + 1)
u_dense = np.linspace(0, 1, 3000)

sx_spl = interpolate.splrep(tck_u, xk, k=3, s=0.5)
sy_spl = interpolate.splrep(tck_u, yk, k=3, s=0.5)
sz_spl = interpolate.splrep(tck_u, zk, k=3, s=0.5)

cx = interpolate.splev(u_dense, sx_spl)
cy = interpolate.splev(u_dense, sy_spl)
cz = interpolate.splev(u_dense, sz_spl)

# 归一化到球面
norm = np.sqrt(cx**2 + cy**2 + cz**2)
cx /= norm
cy /= norm
cz /= norm

# ── 沿曲线均匀取 1000 个红色点 ───────────────────────────────
idx = np.linspace(0, len(cx) - 1, 1000, dtype=int)
rx, ry, rz = cx[idx], cy[idx], cz[idx]

# ── 绘图 ───────────────────────────────────────────────────────
fig = plt.figure(figsize=(8, 7), facecolor='white')
ax = fig.add_subplot(111, projection='3d')
ax.set_box_aspect((1, 1, 1))

# 蓝色球体
ax.plot_surface(sx, sy, sz, color='#2563eb', alpha=0.2, edgecolor='#93c5fd', linewidth=0.3, rstride=2, cstride=2)

# 黑色曲线
ax.plot(cx, cy, cz, color='#111827', linewidth=1.5, zorder=4)

# 红色点（沿曲线）
ax.scatter(rx, ry, rz, color='#dc2626', s=8, alpha=0.7, zorder=5)

# 隐藏坐标轴
ax.axis('off')
ax.grid(False)
ax.set_xticks([])
ax.set_yticks([])
ax.set_zticks([])

fig.patch.set_alpha(0.0)
ax.xaxis.pane.set_visible(False)
ax.yaxis.pane.set_visible(False)
ax.zaxis.pane.set_visible(False)
ax.xaxis.pane.set_alpha(0)
ax.yaxis.pane.set_alpha(0)
ax.zaxis.pane.set_alpha(0)

ax.view_init(elev=30, azim=-45)

plt.savefig(png_path, dpi=150, bbox_inches='tight', pad_inches=0.1, facecolor='white', transparent=False)
plt.close()

print(f'PNG: {png_path}')