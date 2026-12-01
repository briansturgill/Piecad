"""Compare user-created parabolic, elliptical, and Bezier edge profiles.

The profiles have the same height and bottom footprint as ``comma``.
The custom decorator joins matching top/bottom profiles to fillet sides.
It requires axis-aligned perpendicular corners, non-overlapping corner boxes,
incident edges at least twice the size, and segments of at least 64 divisible
by eight. Nonadjacent corner boxes must not overlap. With flip_on_top=False,
the top surface meets the vertical fillet at a sharp transition.
Run this file to view and save a separate 3MF model for each profile.
"""

import math

from piecad import (
    Config,
    ValidationError,
    Vec3,
    cube,
    cuboid,
    difference,
    intersect,
    polygon,
    register_decorator_for_edge_modification,
    register_profile_for_edge_modification,
    save,
    text,
    union,
    view,
    view_all_now,
)


def make_profile(axis_ratio, *, bezier=False):
    """Create 3D and 2D profile functions for a printable curve."""

    def profile_2d(size=2.0, overhang=1e-5, segments=-1):
        if not math.isfinite(size) or size <= 0:
            raise ValueError("size must be finite and positive")
        if not math.isfinite(overhang) or overhang < 0:
            raise ValueError("overhang must be finite and non-negative")
        if segments == -1:
            segments = Config.get_default_segments()
        if not isinstance(segments, int) or segments < 3:
            raise ValueError("segments must be an integer of at least 3")

        width = size * (2 - math.sqrt(2))
        if bezier:
            w = width / size

            def curve(t):
                return (
                    size * ((3 * w - 1) * t**2 + (1 - 2 * w) * t**3),
                    size * (1 - t),
                )

        elif axis_ratio is None:
            drop = 2 * (size - width)

            def curve(t):
                return (drop * t * t / 2, size - drop * t)

        else:
            ratio = axis_ratio
            q = ratio / (math.hypot(1, ratio) + ratio)
            drop = (size - width) / (1 - q)
            angle = math.atan(1 / ratio)
            vertical_radius = drop * math.hypot(1, ratio)
            horizontal_radius = ratio * vertical_radius

            def curve(t):
                theta = angle * t
                return (
                    2 * horizontal_radius * math.sin(theta / 2) ** 2,
                    size - vertical_radius * math.sin(theta),
                )

        steps = max(8, math.ceil(segments / 8))
        points = [(-overhang, -overhang)]
        if overhang:
            points.append((width + overhang, -overhang))
        points.append((width, 0))
        first_step = steps - 1 if bezier else steps
        points.extend(curve(i / steps) for i in range(first_step, -1, -1))
        if overhang:
            points.append((-overhang, size))
        return polygon([[(x - size / 2, z - size / 2) for x, z in points]])

    def profile_3d(edge, size=2.0, overhang=1e-5, flip_on_top=True, segments=-1):
        start, end, first_normal, second_normal = edge
        length = Vec3.distance(start, end)
        if not math.isfinite(length) or length <= 0:
            raise ValueError("edge length must be finite and positive")
        shape = profile_2d(size=size, overhang=overhang, segments=segments)

        if first_normal[2] == second_normal[2]:
            swap = tuple(first_normal) < tuple(second_normal)
        else:
            swap = first_normal[2] < second_normal[2]
        vertical = math.hypot(end[0] - start[0], end[1] - start[1]) <= length * 1e-10
        top = (
            not vertical
            and max(first_normal[2], second_normal[2]) > 1e-10
            and min(first_normal[2], second_normal[2]) >= -1e-10
        )
        if swap != (flip_on_top and top):
            shape = shape.transform(((0, 1, 0), (1, 0, 0)))

        return shape.extrude(length).translate((0, 0, -length / 2)).rotate((90, 0, 90))

    return profile_3d, profile_2d


PROFILES = {
    "parabola": make_profile(None),
    "ellipse_2_1": make_profile(2),
    "ellipse_4_1": make_profile(4),
    "bezier": make_profile(None, bezier=True),
}


def profile_corner(
    corner, edges, *, original, modified, size, overhang, flip_on_top, segments
):
    """Round a right-angle corner for matching profiles and fillet sides."""
    if segments < 64 or segments % 8:
        raise ValidationError(
            "profile corners require segments of at least 64, divisible by 8"
        )
    normals = []
    side_edges, rim_edges = [], []
    for edge, profile in edges:
        for normal in edge[2:]:
            if not any(Vec3.dot(normal, existing) > 1 - 1e-7 for existing in normals):
                normals.append(normal)
        direction = Vec3.sub(edge[1], edge[0])
        length = Vec3.length(direction)
        if length + 1e-8 * max(1.0, length) < 2 * size:
            raise ValidationError("profile corner regions may overlap")
        if math.hypot(direction[0], direction[1]) <= length * 1e-10:
            side_edges.append(profile)
        else:
            rim_edges.append(profile)

    horizontal = [normal for normal in normals if abs(abs(normal[2]) - 1) < 1e-6]
    sides = sorted(normal for normal in normals if abs(normal[2]) < 1e-6)
    if (
        len(normals) != 3
        or len(horizontal) != 1
        or len(sides) != 2
        or any(abs(Vec3.dot(a, b)) > 1e-6 for a in normals for b in normals if a != b)
    ):
        raise ValidationError(
            "profile corners require perpendicular horizontal and vertical faces"
        )
    if any(sum(abs(value) > 1e-10 for value in normal) != 1 for normal in normals):
        raise ValidationError("profile corners require axis-aligned faces")
    if (
        side_edges != ["fillet"]
        or len(rim_edges) != 2
        or rim_edges[0] != rim_edges[1]
        or rim_edges[0] not in PROFILES
    ):
        raise ValidationError(
            "profile corners require fillet sides and matching experimental profiles"
        )
    axes = (*sides, horizontal[0])
    center = tuple(corner[i] - size * sum(axis[i] for axis in axes) for i in range(3))
    matrix = tuple((axes[0][i], axes[1][i], axes[2][i], center[i]) for i in range(3))
    corner_box = cube(size).transform(matrix)
    if difference(corner_box, original).volume() > 1e-8 * size**3:
        raise ValidationError("profile corner region must be inside the original object")

    profile = PROFILES[rim_edges[0]][1](size=size, overhang=0, segments=segments)
    boundary = [
        (x + size / 2, z + size / 2)
        for x, z in profile.to_paths()[0]
        if abs(x + size / 2) > 1e-7 * size or abs(z + size / 2) > 1e-7 * size
    ]
    boundary.sort(key=lambda point: point[1], reverse=True)
    if horizontal[0][2] > 0 and not flip_on_top:
        # Swapping the profile axes places its point at the top corner.
        section = (
            [(0, 0), (size, 0)]
            + [(size - z, size - x) for x, z in reversed(boundary)]
            + [(0, size)]
        )
    else:
        section = [(0, 0)] + [(size - x, size - z) for x, z in boundary] + [(0, size)]
    shape = polygon([section]).revolve(segments=segments).transform(matrix)
    return corner_box, intersect(corner_box, shape, original)


if __name__ == "__main__":
    for name, functions in PROFILES.items():
        register_profile_for_edge_modification(name, *functions)
    register_decorator_for_edge_modification("profile_corner", profile_corner)

    dimensions = (30, 20, 10)
    edge_size = 3
    for name in PROFILES:
        example = cuboid(dimensions).modify_edges(
            (name, "fillet", name), size=edge_size, segments=64, decorator="profile_corner", flip_on_top=False
        )
        label = text(5, name, 0)
        x1, y1, x2, y2 = label.bounding_box()
        margin = edge_size * (2 - math.sqrt(2)) + 0.5
        scale = min(
            1.0,
            (dimensions[0] - 2 * margin) / (x2 - x1),
            (dimensions[1] - 2 * margin) / (y2 - y1),
        )
        label = (
            label.scale((scale, scale))
            .center()
            .extrude(0.6)
            .translate((dimensions[0] / 2, dimensions[1] / 2, dimensions[2]))
        )
        example = union(example, label)
        print(example.num_verts(), example.num_faces())
        save(f"{name}.3mf", example)
        view(example, name)
    view_all_now()
