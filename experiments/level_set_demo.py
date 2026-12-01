"""Use a level-set cutter to transition one edge from fillet to elliptic.

Run with ``bin/python experiments/level_set_demo.py`` from the project root.
The viewer shows the cutter and the finished part. The part is also saved as
``level_set_demo.3mf`` in Piecad's configured save directory.
"""

import math

import manifold3d as m

from piecad import Obj3d, cuboid, difference, save, view, view_all_now


LENGTH = 40.0
WIDTH = 20.0
HEIGHT = 20.0
SIZE = 6.0
EDGE_LENGTH = 0.4
OVERHANG = 1.0


def cutter_field(x, y, z):
    """Positive inside the cutter; zero describes its surface.

    The cross section is outside a quarter ellipse centered at
    (width, HEIGHT - SIZE). Its horizontal radius changes along X; its
    vertical radius stays SIZE. At x=0 both radii are SIZE (a fillet),
    and at x=LENGTH the horizontal radius is the Piecad elliptic width.
    """
    t = max(0.0, min(1.0, x / LENGTH))
    t = t * t * (3 - 2 * t)
    ellipse_width = SIZE * (2 - math.sqrt(2))
    radius = SIZE + (ellipse_width - SIZE) * t
    distance = math.hypot((y - radius) / radius, (z - (HEIGHT - SIZE)) / SIZE)

    # This is an implicit field, not an exact signed distance to the surface.
    return min(
        (distance - 1) * radius,
        radius - y,
        z - (HEIGHT - SIZE),
        x + OVERHANG,
        LENGTH + OVERHANG - x,
        y + OVERHANG,
        HEIGHT + OVERHANG - z,
    )


def main():
    bounds = (
        -2 * OVERHANG,
        -2 * OVERHANG,
        HEIGHT - SIZE - OVERHANG,
        LENGTH + 2 * OVERHANG,
        SIZE + OVERHANG,
        HEIGHT + 2 * OVERHANG,
    )
    manifold = m.Manifold.level_set(cutter_field, bounds, EDGE_LENGTH)
    if manifold.status() != m.Error.NoError:
        raise RuntimeError(f"level-set cutter failed: {manifold.status()}")

    mesh = manifold.to_mesh64()
    cutter = Obj3d(manifold)
    result = difference(cuboid((LENGTH, WIDTH, HEIGHT)), cutter)
    print(
        f"Level-set cutter mesh: {len(mesh.vert_properties)} vertices, "
        f"{len(mesh.tri_verts)} triangles"
    )
    print(f"Finished part: {result.num_verts()} vertices, volume {result.volume():.3f}")
    view(cutter, "Level-set cutter: fillet to elliptic")
    view(result, "Finished part: fillet at x=0, elliptic at x=40")
    save("level_set_demo.3mf", result)
    view_all_now()


if __name__ == "__main__":
    main()
