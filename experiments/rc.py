from piecad import *
o = rounded_cuboid((20, 16, 18), mod_type="triple_bevel", rounding_radius=3.0, segments=100)
save("rc.3mf", o)
save("rc.glb", o)
