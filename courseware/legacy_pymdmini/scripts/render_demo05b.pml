# PyMOL rendering script -- Demo 5b: NH3 improper dihedral
bg white
set ray_shadow, off
set specular, off
set ambient, 0.4
set antialias, 2
set defer_builds_mode, 3

load demo_05b.pdb, traj
hide all
show spheres, traj
show sticks, traj
set sphere_scale, 0.25
color white, traj and (name H1)
color white, traj and (name H2)
color white, traj and (name H3)
color blue,  traj and (name N)
set stick_color, gray50

frame 1
orient
turn x, 90
turn y, 15
zoom all, 0.15

python
import os
from pymol import cmd
import numpy as np
n_states = cmd.count_states("traj")
print("Number of states: %d" % n_states)
cmd.orient()
cmd.turn("x", -90)
cmd.turn("y", 15)
cmd.zoom("all", 0.15)
ref = list(cmd.get_view())
dx = ref[9] - ref[12]
dy = ref[10] - ref[13]
dz = ref[11] - ref[14]
if not os.path.exists("frames"):
    os.mkdir("frames")
for i in range(1, n_states + 1):
    cmd.frame(i)
    com = cmd.centerofmass("traj")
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
