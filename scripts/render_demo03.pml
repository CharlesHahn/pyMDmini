# PyMOL rendering script -- Demo 3: Bond vibration (harmonic oscillator)
#
# Usage:
#   cd project_dir
#   pymol -cq scripts/render_demo03.pml
#
# Then:
#   python3 scripts/overlay_demo03.py
#   ffmpeg -y -framerate 10 -i frames/frame_%05d.png \
#          -c:v libx264 -pix_fmt yuv420p -crf 18 demo_03.mp4


# ===== Setup =====
bg white
set ray_shadow, off
set specular, off
set ambient, 0.4
set antialias, 2
set defer_builds_mode, 3


# ===== Load trajectory =====
load demo_03.pdb, traj
hide all
show spheres, traj
show sticks, traj
alter traj, vdw=0.5
rebuild


# ===== Create bond frame-by-frame, then color =====
python
from pymol import cmd
n = cmd.count_states("traj")
for s in range(1, n+1):
    cmd.frame(s)
    cmd.bond("(index 1)", "(index 2)")
    cmd.color("gray70", "(index 1)")
    cmd.color("red", "(index 2)")
cmd.frame(1)
cmd.set("stick_radius", 0.08)
cmd.set("stick_color", "gray50")
python end


# ===== Labels =====
pseudoatom label_C, pos=[-0.02, -0.15, 0]
label label_C, "C"
set label_size, 28, label_C
set label_color, gray70, label_C
set label_font_id, 7
hide everything, label_C

pseudoatom label_O, pos=[0.17, -0.15, 0]
label label_O, "O"
set label_size, 28, label_O
set label_color, red, label_O
set label_font_id, 7
hide everything, label_O


# ===== Fix viewpoint =====
zoom all, 3
frame 1
orient
turn y, 15
turn x, 10
zoom all, 2.0


# ===== Render each frame =====
python
import os
from pymol import cmd

n_states = cmd.count_states("traj")
print("Number of states: %d" % n_states)

view = cmd.get_view()

if not os.path.exists("frames"):
    os.mkdir("frames")

for i in range(1, n_states + 1):
    cmd.frame(i)
    cmd.set_view(view)
    cmd.refresh()
    cmd.ray(1920, 1080)
    out = "frames/frame_%05d.png" % i
    cmd.png(out, dpi=150)
    if i % 40 == 0:
        print("  [%d/%d] %s" % (i, n_states, out))

print("---")
print("Done!")
python end
