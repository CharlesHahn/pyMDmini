# PyMOL rendering script -- Demo 4: Water molecule angle bend
#
# Usage:
#   cd project_dir
#   pymol -cq scripts/render_demo04.pml
#
# Then:
#   python3 scripts/overlay_demo04.py
#   ffmpeg -y -framerate 10 -i frames/frame_%05d.png \
#          -c:v libx264 -pix_fmt yuv420p -crf 18 demo_04.mp4


# ===== Setup =====
bg white
set ray_shadow, off
set specular, off
set ambient, 0.4
set antialias, 2
set defer_builds_mode, 3


# ===== Load trajectory =====
load demo_04.pdb, traj
hide all
show spheres, traj
show sticks, traj
alter traj, vdw=0.4
rebuild


# ===== Create bonds frame-by-frame, color =====
python
from pymol import cmd
n = cmd.count_states("traj")
for s in range(1, n+1):
    cmd.frame(s)
    cmd.bond("(index 1)", "(index 2)")
    cmd.bond("(index 1)", "(index 3)")
    cmd.color("red",     "(index 1)")   # O
    cmd.color("gray90",  "(index 2)")   # H1
    cmd.color("gray90",  "(index 3)")   # H2
cmd.frame(1)
cmd.set("stick_radius", 0.06)
cmd.set("stick_color", "gray50")
python end


# ===== Labels =====
pseudoatom label_O, pos=[0.00, -0.1, 0]
label label_O, "O"
set label_size, 26, label_O
set label_color, red, label_O
set label_font_id, 7
hide everything, label_O

pseudoatom label_H1, pos=[0.09, 0.06, 0]
label label_H1, "H1"
set label_size, 26, label_H1
set label_color, gray30, label_H1
set label_font_id, 7
hide everything, label_H1

pseudoatom label_H2, pos=[-0.09, 0.06, 0]
label label_H2, "H2"
set label_size, 26, label_H2
set label_color, gray30, label_H2
set label_font_id, 7
hide everything, label_H2


# ===== Fix viewpoint =====
zoom all, 3
frame 1
orient
turn y, 15
turn x, 10
zoom all, 1.8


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
    if i % 30 == 0:
        print("  [%d/%d] %s" % (i, n_states, out))

print("---")
print("Done!")
python end
