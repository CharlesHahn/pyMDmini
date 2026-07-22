#!/usr/bin/env python3
"""
在 PyMOL 渲染的 PNG 帧上叠加物理量信息（左上角 HUD）。

读取 demo_01.pdb 的 TITLE 行获取每帧步数，计算:
  - Time [ps] = step * DT
  - Velocity [nm/ps] = 从 PDB 坐标计算（当前帧位置 - 前一帧位置）/ DT
  - Total Energy [kJ/mol] = 0 (Demo 1 静止无外力)

用法:
  python3 scripts/overlay_labels.py
"""

import os
import re
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# ===== 参数 =====
INPUT_DIR = "frames"
DT = 0.01                   # 时间步长 [ps]
OUTPUT_EVERY = 5            # 每 N 步输出一帧


def read_steps_from_pdb(pdb_path="demo_01.pdb"):
    """读取 PDB 的 TITLE 行，提取每帧的 step 编号。"""
    steps = []
    with open(pdb_path, "r") as f:
        for line in f:
            if line.startswith("TITLE"):
                m = re.search(r"t\s*=\s*(\d+)", line)
                if m:
                    steps.append(int(m.group(1)))
    return steps


def read_coords_from_pdb(pdb_path="demo_01.pdb", frame_suffix="frame_%05d.png"):
    """读取 PDB 每帧的原子坐标。"""
    coords = []
    current_coords = []
    with open(pdb_path, "r") as f:
        for line in f:
            if line.startswith("MODEL"):
                current_coords = []
            elif line.startswith("ATOM") or line.startswith("HETATM"):
                x = float(line[30:38]) * 0.1  # PDB 是 Å，转 nm
                y = float(line[38:46]) * 0.1
                z = float(line[46:54]) * 0.1
                current_coords.append([x, y, z])
            elif line.startswith("ENDMDL"):
                coords.append(np.array(current_coords))
    return coords


def main():
    # 读取 PDB 信息
    print("读取 PDB 信息...")
    steps = read_steps_from_pdb()
    coords_list = read_coords_from_pdb()

    if not steps or not coords_list:
        print("错误: PDB 未找到有效帧")
        return

    n_frames = min(len(steps), len(coords_list))
    print(f"共 {n_frames} 帧")

    # 计算每帧速度（当前帧位置 - 前一帧位置）/ DT/OUTPUT_EVERY
    # 总共 N_STEPS 步，每 OUTPUT_EVERY 步输出一帧
    velocities = [0.0]  # 第一帧速度设为 0
    for i in range(1, n_frames):
        dr = coords_list[i][0] - coords_list[i-1][0]
        v_instant = np.linalg.norm(dr) / (DT * OUTPUT_EVERY)
        velocities.append(v_instant)

    # 遍历每帧叠加文字
    print("叠加 HUD 信息...")

    for i in range(n_frames):
        step = steps[i]
        time_ps = step * DT
        v = velocities[i]
        e_tot = 0.0  # Demo 1 无外力

        # 读图
        fname = os.path.join(INPUT_DIR, f"frame_{i+1:05d}.png")
        if not os.path.exists(fname):
            print(f"  警告: {fname} 不存在，跳过")
            continue

        img = Image.open(fname).convert("RGB")
        draw = ImageDraw.Draw(img)

        # 尝试系统字体，不行就用默认
        font_large = None
        font_small = None
        try:
            font_large = ImageFont.truetype(
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 56)
            font_small = ImageFont.truetype(
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 44)
        except (OSError, IOError):
            pass

        # 半透明背景
        margin = 30
        box_w = 680
        box_h = 230
        box_y0 = 30
        draw.rectangle([margin, box_y0, margin + box_w, box_y0 + box_h],
                       fill=(255, 255, 255, 200))

        # 文字内容
        lines = [
            ("Time:          %.2f ps" % time_ps, font_large),
            ("Velocity:      %.2f nm/ps" % v, font_small),
            ("Total Energy:  0.00 kJ/mol", font_small),
        ]

        y = box_y0 + 15
        for text, font in lines:
            draw.text((margin + 15, y), text, fill="black", font=font)
            y += 68 if font is font_large else 56

        img.save(fname)

        if (i + 1) % 10 == 0:
            print(f"  [{i+1}/{n_frames}]")

    print("---")
    print("Done! 所有帧已叠加标签")
    print("Now run: ffmpeg -y -framerate 10 -i frames/frame_%05d.png -c:v libx264 -pix_fmt yuv420p -crf 18 demo_01.mp4")


if __name__ == "__main__":
    main()
