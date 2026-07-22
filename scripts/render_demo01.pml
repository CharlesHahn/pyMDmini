# PyMOL rendering script -- Demo 1: Static particle
#
# Usage:
#   cd project_dir
#   pymol -cq scripts/render_demo01.pml
#
# Output: frames/frame_00001.png ~ frames/frame_00040.png
#
# Overlay labels:
#   python3 scripts/overlay_labels.py
#
# Make video:
#   ffmpeg -y -framerate 10 -i frames/frame_%05d.png \
#          -c:v libx264 -pix_fmt yuv420p -crf 18 demo_01.mp4


# ===== Setup =====
bg white
set ray_shadow, off
set specular, off
set ambient, 0.4
set antialias, 2
set defer_builds_mode, 3


# ===== Load trajectory =====
load demo_01.pdb, traj
hide all
show spheres, traj
color blue, traj
alter traj, vdw=1.0
rebuild

zoom all, 3

frame 1
orient
turn y, 20
turn x, 15
zoom all, 3.5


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
    if i % 10 == 0:
        print("  [%d/%d] %s" % (i, n_states, out))

print("---")
print("Done!")
python end
