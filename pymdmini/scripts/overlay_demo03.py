#!/usr/bin/env python3
"""
在 PyMOL 渲染的 PNG 帧上叠加 Demo 3 物理量信息。

读取 demo_03_data.csv 获取每帧的:
  - step, time, epot, ekin, etot, r (bond length), vC, vO

用法:
  python3 scripts/overlay_demo03.py
"""

import os
import csv
from PIL import Image, ImageDraw, ImageFont


FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG  = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def load_frame_data(csv_path="demo_03_data.csv"):
    rows = []
    with open(csv_path, "r") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append({
                "frame": len(rows) + 1,
                "step": int(r["step"]),
                "time": float(r["time"]),
                "epot": float(r["epot"]),
                "ekin": float(r["ekin"]),
                "etot": float(r["etot"]),
                "r":    float(r["r"]),
                "vC":   float(r["vC"]),
                "vO":   float(r["vO"]),
            })
    return rows


def overlay_frame(img_path, data, font_bold, font_reg):
    img = Image.open(img_path).convert("RGB")
    draw = ImageDraw.Draw(img)

    margin = 30
    box_w = 720
    box_h = 310
    box_y0 = 30
    draw.rectangle([margin, box_y0, margin + box_w, box_y0 + box_h],
                   fill=(255, 255, 255, 220))

    lines = [
        ("Time:           %.4f ps"     % data["time"], font_bold),
        ("Bond Length:    %.4f nm"     % data["r"],    font_bold),
        ("E_pot:          %.2f kJ/mol" % data["epot"], font_reg),
        ("E_kin:          %.2f kJ/mol" % data["ekin"], font_reg),
        ("E_total:        %.2f kJ/mol" % data["etot"], font_reg),
        ("v_C:            %+.4f nm/ps" % data["vC"],   font_reg),
        ("v_O:            %+.4f nm/ps" % data["vO"],   font_reg),
    ]

    y = box_y0 + 8
    for text, font in lines:
        draw.text((margin + 12, y), text, fill="black", font=font)
        y += 40

    img.save(img_path)


def main():
    print("读取数据...")
    frames = load_frame_data()
    print(f"共 {len(frames)} 帧")

    font_bold = None
    font_reg = None
    try:
        font_bold = ImageFont.truetype(FONT_BOLD, 38)
        font_reg  = ImageFont.truetype(FONT_REG,  28)
    except:
        pass

    print("叠加 HUD...")
    for i, data in enumerate(frames):
        fname = os.path.join("frames", f"frame_{i+1:05d}.png")
        if not os.path.exists(fname):
            print(f"  警告: {fname} 不存在")
            continue
        overlay_frame(fname, data, font_bold, font_reg)
        if (i + 1) % 40 == 0:
            print(f"  [{i+1}/{len(frames)}]")

    print("---")
    print("Done!")
    print("Now run:")
    print("  ffmpeg -y -framerate 10 -i frames/frame_%05d.png -c:v libx264 -pix_fmt yuv420p -crf 18 demo_03.mp4")


if __name__ == "__main__":
    main()
