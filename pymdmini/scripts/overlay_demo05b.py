#!/usr/bin/env python3
"""Overlay HUD for Demo 5b: NH3 improper."""
import os, csv
from PIL import Image, ImageDraw, ImageFont

FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

rows = []
with open("demo_05b_data.csv") as f:
    for r in csv.DictReader(f):
        rows.append({"time":float(r["time"]),"epot":float(r["epot"]),"ekin":float(r["ekin"]),"etot":float(r["etot"]),"dz":float(r["out_of_plane"])})

fb = ImageFont.truetype(FONT_B, 36) if os.path.exists(FONT_B) else None
fr = ImageFont.truetype(FONT_R, 26) if os.path.exists(FONT_R) else None
n = len(rows)
for i, d in enumerate(rows):
    img = Image.open(f"frames/frame_{i+1:05d}.png").convert("RGB")
    draw = ImageDraw.Draw(img)
    draw.rectangle([30,30,30+700,30+260], fill=(255,255,255,220))
    lines = [
        (f"Time:          {d['time']:.4f} ps", fb),
        (f"N out-of-plane: {d['dz']:.4f} nm", fb),
        (f"E_pot:         {d['epot']:.2f} kJ/mol", fr),
        (f"E_kin:         {d['ekin']:.2f} kJ/mol", fr),
        (f"E_total:       {d['etot']:.2f} kJ/mol", fr),
    ]
    y = 38
    for txt, font in lines:
        draw.text((42, y), txt, fill="black", font=font)
        y += 40 if font is fb else 36
    if (i+1)%40==0: print(f"  [{i+1}/{n}]")
    img.save(f"frames/frame_{i+1:05d}.png")
print(f"Done! {n} frames")
