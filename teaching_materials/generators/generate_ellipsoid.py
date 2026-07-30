#!/home/hanyl/.micromamba/envs/mamba/bin/python
"""绘制椭球"""

import os
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D

output_dir = '/mnt/work1/PMO/hanyl/生信工作/202607分中心培训授课/授课辅助资料'
png_path = os.path.join(output_dir, 'ellipsoid.png')

# 椭球参数
a, b, c = 1.8, 1.2, 0.8

# 参数化
phi = np.linspace(0, 2 * np.pi, 60)
theta = np.linspace(0, np.pi, 60)
phi, theta = np.meshgrid(phi, theta)

x = a * np.sin(theta) * np.cos(phi)
y = b * np.sin(theta) * np.sin(phi)
z = c * np.cos(theta)

fig = plt.figure(figsize=(8, 7), facecolor='white')
ax = fig.add_subplot(111, projection='3d')
ax.set_box_aspect((a, b, c))

# 椭球表面
ax.plot_surface(x, y, z, color='#2563eb', alpha=0.25, edgecolor='#93c5fd', linewidth=0.3, rstride=2, cstride=2)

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

ax.view_init(elev=25, azim=-50)

plt.savefig(png_path, dpi=150, bbox_inches='tight', pad_inches=0.1, facecolor='white', transparent=False)
plt.close()

print(f'PNG: {png_path}')