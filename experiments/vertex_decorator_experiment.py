"""Compare spherical fillet and sphere-and-cone comma corners."""

import argparse
import math
from pathlib import Path

from piecad import cone, cube, difference, intersect, save, sphere, union


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", default="vertex_decorator_experiment.3mf")
    args = parser.parse_args()

    cube_size = 24
    edge_size = 6
    segments = 64

    filleted = cube(cube_size).modify_edges("fillet", size=edge_size, segments=segments)
    inner = cube_size - edge_size
    decorated = filleted
    for box_origin, sphere_center in (
        ((inner, inner, inner), (inner, inner, inner)),
        ((inner, inner, 0), (inner, inner, edge_size)),
    ):
        corner_box = cube(edge_size).translate(box_origin)
        ball = sphere(edge_size, segments=segments).translate(sphere_center)
        if box_origin[2] == 0:
            sqrt2 = math.sqrt(2)
            taper = cone(
                edge_size * (1 - 1 / sqrt2),
                edge_size * (sqrt2 - 1),
                edge_size / sqrt2,
                segments=segments,
            ).translate((inner, inner, 0))
            ball = union(ball, taper)
        patch = intersect(corner_box, ball)
        decorated = union(difference(decorated, corner_box), patch)

    output = Path(args.output).resolve()
    save(
        str(output),
        filleted.color("lightblue"),
        decorated.translate((cube_size + 10, 0, 0)).color("orange"),
    )
    print("Decorated cube: spherical top fillet, sphere-and-cone bottom comma")
    print(f"Original on the left, decorated on the right: {output}")


if __name__ == "__main__":
    main()
