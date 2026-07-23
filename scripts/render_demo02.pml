# PyMOL rendering script -- Demo 2: LJ + Coulomb interaction
#
# Usage:
#   cd project_dir
#   pymol -cq scripts/render_demo02.pml
#
# Then:
#   python3 scripts/overlay_demo02.py
#   ffmpeg -y -framerate 10 -i frames/frame_%05d.png \
#          -c:v libx264 -pix_fmt yuv420p -crf 18 demo_02.mp4


# ===== Setup =====
bg white
set ray_shadow, off
set specular, off
set ambient, 0.4
set antialias, 2
set defer_builds_mode, 3


# ===== Load trajectory =====
load demo_02.pdb, traj
hide all
show spheres, traj
alter traj, vdw=0.6
rebuild


# ===== Color A blue, B red across all states =====
python
from pymol import cmd
# color by atom index across states
cmd.color("blue", "traj and (state 1 and index 1)")
cmd.color("red",  "traj and (state 1 and index 2)")
n = cmd.count_states("traj")
for s in range(2, n+1):
    cmd.color("blue", "traj and (state %d and index 1)" % s)
    cmd.color("red",  "traj and (state %d and index 2)" % s)
python end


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
    if i % 20 == 0:
        print("  [%d/%d] %s" % (i, n_states, out))

print("---")
print("Done!")
python end
