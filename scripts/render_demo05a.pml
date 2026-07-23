# PyMOL rendering script -- Demo 5a: H2O2 proper dihedral
bg white
set ray_shadow, off
set specular, off
set ambient, 0.4
set antialias, 2
set defer_builds_mode, 3

load demo_05a.pdb, traj
hide all
show spheres, traj
show sticks, traj
set sphere_scale, 0.25

color white, traj and (name H1)
color red, traj and (name O1)
color red, traj and (name O2)
color white, traj and (name H2)
set stick_color, gray50

frame 1
orient
turn y, 15
turn x, 10
zoom all, 1.0

python
import os
from pymol import cmd
import numpy as np
n_states = cmd.count_states("traj")
print("Number of states: %d" % n_states)
# Get initial view (rotation + zoom + center)
cmd.orient()
cmd.turn("y", 15)
cmd.turn("x", 10)
cmd.zoom("all", 1.0)
ref = list(cmd.get_view())
# ref[0:8] = 3x3 rotation (column-major)
# ref[9:11] = camera position (world coords)
# ref[12:14] = origin / look-at point
# Calculate offset from origin to camera
dx = ref[9] - ref[12]
dy = ref[10] - ref[13]
dz = ref[11] - ref[14]
if not os.path.exists("frames"):
    os.mkdir("frames")
for i in range(1, n_states + 1):
    cmd.frame(i)
    com = cmd.centerofmass("traj")
    # Set origin to COM, camera = COM + offset (preserves rotation + zoom)
    ref[9] = com[0] + dx
    ref[10] = com[1] + dy
    ref[11] = com[2] + dz
    ref[12] = com[0]
    ref[13] = com[1]
    ref[14] = com[2]
    cmd.set_view(ref)
    cmd.refresh()
    cmd.ray(1920, 1080)
    cmd.png("frames/frame_%05d.png" % i, dpi=150)
    if i % 40 == 0:
        print("  [%d/%d]" % (i, n_states))
print("Done!")
python end
