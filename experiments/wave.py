"""A user-registered fillet whose radius waves along straight edges.

Register ``wave_3d`` with a ``None`` 2D profile to use it with straight
edges. Distances are in millimeters; the radius oscillates between zero
and size, with a half-wavelength of at most 5 mm and peaks at both ends.
Circular rims are not supported.
"""

import math
import warnings

from piecad import (
    Config,
    Obj3d,
    Vec3,
    cuboid,
    polyhedron,
    register_profile_for_edge_modification,
    save,
    view,
    view_all_now,
)


def wave_3d(edge, size=2.0, overhang=1e-5, flip_on_top=True, segments=-1):
    """Return a fillet cutter with radius varying between zero and size."""
    if not math.isfinite(size) or size <= 0:
        raise ValueError("size must be finite and positive")
    if not math.isfinite(overhang) or overhang < 0:
        raise ValueError("overhang must be finite and non-negative")
    length = Vec3.distance(edge[0], edge[1])
    if not math.isfinite(length) or length <= 0:
        raise ValueError("edge length must be finite and positive")
    if segments == -1:
        segments = Config.get_default_segments()
    if not isinstance(segments, int) or segments < 3:
        raise ValueError("segments must be an integer of at least 3")
    if overhang == 0:
        warnings.warn(
            "Zero overhang can leave zero-volume artifacts when cutting wave edges",
            UserWarning,
            stacklevel=2,
        )

    reach = size / 2 + overhang
    waves = max(1, math.ceil(length / 10))
    # Include every wave peak and trough as a mesh section before warping.
    sections = 16 * waves
    arc_steps = math.ceil(segments / 4)
    profile = [(-reach, -reach), (reach, -reach)]
    if overhang:
        profile.append((size / 2, -size / 2))
    for i in range(1, arc_steps + 1):
        angle = math.pi / 2 * (1 - i / arc_steps)
        profile.append(
            (size / 2 - size * math.cos(angle), size / 2 - size * math.sin(angle))
        )
    if overhang:
        profile.append((-reach, reach))

    count = len(profile)
    vertices = []
    rings = []
    for i in range(sections + 1):
        x = -length / 2 + length * i / sections
        if i % 16 == 8:
            # At zero radius, retain only the overhang outside the object's edge.
            if overhang:
                start = len(vertices)
                vertices.extend(
                    (x, y, z)
                    for y, z in (
                        (-reach, -reach),
                        (-size / 2, -reach),
                        (-size / 2, -size / 2),
                        (-reach, -size / 2),
                    )
                )
                ring = [start, start + 1] + [start + 2] * (count - 3) + [start + 3]
                rings.append((ring, ring))
            else:
                # Without overhang, adjacent lobes meet only at a point.
                left = len(vertices)
                vertices.extend([(x, -size / 2, -size / 2)] * 2)
                rings.append(([left] * count, [left + 1] * count))
        else:
            start = len(vertices)
            vertices.extend((x, y, z) for y, z in profile)
            ring = list(range(start, start + count))
            rings.append((ring, ring))

    faces = []
    first, last = rings[0][1], rings[-1][0]
    for i in range(1, count - 1):
        faces.append((first[0], first[i + 1], first[i]))
        faces.append((last[0], last[i], last[i + 1]))
    for section in range(sections):
        left, right = rings[section][1], rings[section + 1][0]
        for i in range(count):
            a, b = left[i], left[(i + 1) % count]
            c, d = right[(i + 1) % count], right[i]
            if a != b and b != c and c != a:
                faces.append((a, b, c))
            if a != c and c != d and d != a:
                faces.append((a, c, d))
    cutter = polyhedron(vertices, faces, check="batch")

    def warp(point):
        x, y, z = point
        scale = 0.5 + 0.5 * math.cos(2 * math.pi * waves * (x / length + 0.5))
        return (
            x,
            -size / 2 + min(y + size / 2, 0) + scale * max(y + size / 2, 0),
            -size / 2 + min(z + size / 2, 0) + scale * max(z + size / 2, 0),
        )

    return Obj3d(cutter.mo.warp(warp))


if __name__ == "__main__":
    register_profile_for_edge_modification("wave", wave_3d, None)
    example = cuboid((60, 40, 20)).modify_edges("wave", size=3, segments=64)
    save("wave_fillet.3mf", example)
    view(example, "Wave fillet")
    view_all_now()
