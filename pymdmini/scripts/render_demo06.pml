# PyMOL rendering script -- Demo 6: LJ fluid NVE with PBC box
# Face-on view: camera looks straight at one face of the cubic box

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

show cell
set cell_color, grey60

python
import os
from pymol import cmd

# Box is 25.0 A (PDB unit), center at (12.5, 12.5, 12.5)
# Identity rotation, camera along +z for face-on view
center = [12.5, 12.5, 12.5]

view = [
    1.0, 0.0, 0.0,  # rotation col 0
    0.0, 1.0, 0.0,  # rotation col 1
    0.0, 0.0, 1.0,  # rotation col 2
    center[0], center[1], center[2] + 50.0,  # camera
    center[0], center[1], center[2],          # target
    20.0,                                      # fov
    -1.0, -1.0                                 # clipping (auto)
]
cmd.set_view(view)
cmd.zoom("all", 1.2)

n_states = cmd.count_states("traj")
print("Number of states: %d" % n_states)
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
