# PyMOL rendering script -- Demo 6: LJ fluid NVE with PBC box
bg white
set ray_shadow, off
set specular, off
set ambient, 0.4
set antialias, 2

load demo_06.pdb, traj
hide all
show spheres, traj
color marine, traj
set sphere_scale, 0.3

# Show PBC cell box
show cell
set cell_color, grey60

frame 1
orient
turn y, 20
turn x, 15
zoom all, 2.5

python
import os
from pymol import cmd
n_states = cmd.count_states("traj")
print("Number of states: %d" % n_states)
cmd.orient()
cmd.turn("y", 20)
cmd.turn("x", 15)
cmd.zoom("all", 2.5)
ref = list(cmd.get_view())
if not os.path.exists("frames"):
    os.mkdir("frames")
for i in range(1, n_states + 1):
    cmd.frame(i)
    cmd.set_view(ref)
    cmd.refresh()
    cmd.ray(1920, 1080)
    cmd.png("frames/frame_%05d.png" % i, dpi=150)
    if i % 20 == 0:
        print("  [%d/%d]" % (i, n_states))
print("Done!")
python end
