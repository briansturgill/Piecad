from collections import defaultdict
from typing import Callable, Sequence
from . import *
from .lin_math import Vec3
from .trigonometry import atan2

__all__ = [
    "modify_circular_edges",
    "modify_edges",
]


def face_normal(
    vertices: Sequence[Sequence[float]], face: Sequence[int]
) -> tuple[float, float, float]:
    """Return a normalized polygon normal using Newell's method."""
    if len(face) < 3:
        raise ValueError(f"A face needs at least three vertices: {face}")

    normal = (0.0, 0.0, 0.0)

    for current_index, next_index in zip(face, face[1:] + face[:1]):
        current = vertices[current_index]
        next_vertex = vertices[next_index]

        normal = (
            normal[0] + (current[1] - next_vertex[1]) * (current[2] + next_vertex[2]),
            normal[1] + (current[2] - next_vertex[2]) * (current[0] + next_vertex[0]),
            normal[2] + (current[0] - next_vertex[0]) * (current[1] + next_vertex[1]),
        )

    length = Vec3.length(normal)
    if length == 0.0:
        raise ValueError(f"Degenerate face has no normal: {face}")

    return Vec3.normalize(normal)


def classify_edges(
    vertices: Sequence[Sequence[float]],
    faces: Sequence[Sequence[int]],
) -> tuple[
    list[
        tuple[
            tuple[int, int],
            float,
            float,
            tuple[float, float, float],
            tuple[float, float, float],
        ]
    ],
    list[
        tuple[
            tuple[int, int],
            float,
            float,
            tuple[float, float, float],
            tuple[float, float, float],
        ]
    ],
]:
    """
    Classify mesh edges as inner (concave) or outer (convex) fillet edges.

    Args:
        vertices:
            Vertex positions, e.g. [(x, y, z), ...].
        faces:
            Polygon faces represented by vertex-index loops.  Faces must use
            consistent winding, with outward-facing normals.

    Returns:
        A tuple of:
            - inner_edges: concave edges, suitable for an inner fillet
            - outer_edges: convex edges, suitable for an outer fillet

        Each entry is a tuple of:
            - edge: a sorted `(vertex_a, vertex_b)` vertex-index pair
            - edge_length
            - signed_angle: the dihedral angle between the faces, in degrees
            - the two adjacent face normals

    Notes:
        Boundary edges and non-manifold edges are ignored because they do not
        have exactly two adjacent faces.
    """
    angle_tolerance = 1e-6

    if not vertices or any(len(vertex) != 3 for vertex in vertices):
        raise ValueError("vertices must be an Nx3 collection")

    face_loops = [list(face) for face in faces]
    normals = [face_normal(vertices, face) for face in face_loops]

    # Maps an undirected edge to:
    # [(face_index, directed_start_vertex, directed_end_vertex), ...]
    edge_faces: dict[tuple[int, int], list[tuple[int, int, int]]] = defaultdict(list)

    for face_index, face in enumerate(face_loops):
        if len(face) < 3:
            raise ValueError(f"Face {face_index} has fewer than 3 vertices")

        for start, end in zip(face, face[1:] + face[:1]):
            if start == end:
                continue

            edge = tuple(sorted((start, end)))
            edge_faces[edge].append((face_index, start, end))

    inner_edges: list[tuple[int, int]] = []
    outer_edges: list[tuple[int, int]] = []

    for edge, adjacent_faces in edge_faces.items():
        # Ignore boundaries (one face) and non-manifold edges (more than two).
        if len(adjacent_faces) != 2:
            continue

        first_face, start, end = adjacent_faces[0]
        second_face, _, _ = adjacent_faces[1]

        edge_vector = Vec3.sub(vertices[end], vertices[start])
        edge_length = Vec3.length(edge_vector)
        if edge_length == 0.0:
            continue

        edge_direction = Vec3.normalize(edge_vector)
        first_normal = normals[first_face]
        second_normal = normals[second_face]

        signed_angle = atan2(
            Vec3.dot(edge_direction, Vec3.cross(first_normal, second_normal)),
            Vec3.dot(first_normal, second_normal),
        )

        # With outward-facing, consistently wound faces:
        # positive = convex/outer, negative = concave/inner.
        if signed_angle > angle_tolerance:
            outer_edges.append(
                (edge, edge_length, signed_angle, first_normal, second_normal)
            )
        elif signed_angle < -angle_tolerance:
            inner_edges.append(
                (edge, edge_length, signed_angle, first_normal, second_normal)
            )

    return inner_edges, outer_edges


def _circular_edge_geometry(
    obj: Obj3d,
    origin: tuple[float, float, float],
    radii: tuple[float, float],
    outward: bool,
) -> tuple[int, int, float]:
    if obj.is_empty():
        raise ValueError(
            "could not uniquely identify the circular edge and material side"
        )
    vertices, faces = obj.to_verts_and_faces()
    _, outer_edges = classify_edges(vertices, faces)
    cx, cy, cz = origin
    rx, ry = radii
    tolerance = 1e-6 * max(1.0, rx, ry)
    sides = set()
    rim_edges = set()

    for edge, _, _, first_normal, second_normal in outer_edges:
        points = [vertices[index] for index in edge]
        if any(
            abs(point[2] - cz) > tolerance
            or abs(math.hypot((point[0] - cx) / rx, (point[1] - cy) / ry) - 1)
            > tolerance / max(rx, ry)
            for point in points
        ):
            continue
        for horizontal, radial in (
            (first_normal, second_normal),
            (second_normal, first_normal),
        ):
            if abs(abs(horizontal[2]) - 1) > 1e-6 or abs(radial[2]) > 1e-6:
                continue
            midpoint_x = (points[0][0] + points[1][0]) / 2 - cx
            midpoint_y = (points[0][1] + points[1][1]) / 2 - cy
            radial_dot = (
                radial[0] * (midpoint_x / rx) / rx + radial[1] * (midpoint_y / ry) / ry
            )
            if (outward and radial_dot > 0) or (not outward and radial_dot < 0):
                sides.add(-1 if horizontal[2] > 0 else 1)
                rim_edges.add(edge)

    if len(sides) != 1:
        raise ValueError(
            "could not uniquely identify the circular edge and material side"
        )

    degrees = defaultdict(int)
    for start, end in rim_edges:
        degrees[start] += 1
        degrees[end] += 1
    segments = len(degrees)
    if (
        segments < 3
        or len(rim_edges) != segments
        or any(count != 2 for count in degrees.values())
    ):
        raise ValueError("circular edge must be a complete, regularly segmented rim")
    angles = sorted(
        math.atan2((vertices[i][1] - cy) / ry, (vertices[i][0] - cx) / rx)
        % (2 * math.pi)
        for i in degrees
    )
    step = 2 * math.pi / segments
    if any(
        abs((angles[(i + 1) % segments] - angles[i]) % (2 * math.pi) - step) > 1e-5
        for i in range(segments)
    ):
        raise ValueError("circular edge must be a complete, regularly segmented rim")
    return sides.pop(), segments, math.degrees(angles[0])


def modify_circular_edges(
    obj: Obj3d,
    mod_type: str,
    origin: tuple[float, float, float],
    radius: float | tuple[float, float],
    outward: bool = True,
    size: float = 4.0,
    overhang: float = 1e-5,
    segments: int = -1,
) -> Obj3d:
    """Cut an XY-plane circular or elliptical rim centered at origin.

    `segments` controls the resolution of curved profile arcs. The cutter's
    revolution is not affected: it must match the rim's own segmentation.
    """
    profile_func = _profiles.get(mod_type, (None, None))[1]
    if profile_func is None:
        raise ValueError(f"Unknown cutter type: {mod_type}")
    _validate_profile_dimensions(size, overhang)
    if len(origin) != 3 or not all(math.isfinite(value) for value in origin):
        raise ValueError("origin must contain three finite components")
    if not isinstance(outward, bool):
        raise TypeError("outward must be a bool")
    if isinstance(radius, tuple):
        if len(radius) != 2:
            raise ValueError("radius must be positive or a pair of positive radii")
        radii = radius
    else:
        radii = (radius, radius)
    if any(not math.isfinite(value) or value <= 0 for value in radii):
        raise ValueError("radius must be positive and finite")
    rx, ry = radii
    if outward and rx <= size + overhang:
        raise ValueError("outer radius must be greater than size plus overhang")

    side, rim_segments, rotation = _circular_edge_geometry(obj, origin, radii, outward)
    profile = profile_func(size=size, overhang=overhang, segments=segments)
    profile = (
        profile.translate((size / 2, size / 2))
        .scale((-1 if outward else 1, side))
        .translate((rx, 0))
    )
    cutter = (
        profile.revolve(segments=rim_segments)
        .rotate((0, 0, rotation))
        .scale((1, ry / rx, 1))
        .translate(origin)
    )
    return difference(obj, cutter).simplify()


def modify_edges(
    obj: Obj3d,
    mod_type: tuple[str, str, str],
    size: float,  # For fillets this is radius
    min_edge_length,
    angle_range,
    include: list[tuple[float, float, float, float, float, float]] | None,
    exclude: list[tuple[float, float, float, float, float, float]] | None,
    overhang=1e-5,
    flip_on_top: bool | None = None,
    segments: int = -1,
    decorator: str | None = None,
) -> Obj3d:
    """
    Modify the edges of an `Obj3d` object.
    This function is used internally by the `modify_edges` and `modify_edge` methods of `Obj3d`.

    `mod_type` must be a `(top, side, bottom)` tuple of profile names; each
    edge is classified by `_edge_position` and cut with the matching profile.
    """
    top_type, side_type, bottom_type = mod_type
    vertices, faces = obj.to_verts_and_faces()
    inner_edges, outer_edges = classify_edges(vertices, faces)

    to_cut = []
    selected_edges = {}

    for t in outer_edges:
        edge, edge_length, signed_angle, first_normal, second_normal = t
        abs_angle = abs(signed_angle)
        if (
            abs_angle < angle_range[0]
            or abs_angle > angle_range[1]
            or edge_length < min_edge_length
        ):
            continue

        v1, v2 = edge
        v1 = vertices[v1]
        v2 = vertices[v2]

        if include is not None:
            inside_include = False
            for bbox in include:
                xmin, ymin, zmin, xmax, ymax, zmax = bbox
                if (
                    xmin <= v1[0] <= xmax
                    and ymin <= v1[1] <= ymax
                    and zmin <= v1[2] <= zmax
                    and xmin <= v2[0] <= xmax
                    and ymin <= v2[1] <= ymax
                    and zmin <= v2[2] <= zmax
                ):
                    inside_include = True
                    break
            if not inside_include:
                continue

        if exclude is not None:
            inside_exclude = False
            for bbox in exclude:
                xmin, ymin, zmin, xmax, ymax, zmax = bbox
                if (
                    xmin <= v1[0] <= xmax
                    and ymin <= v1[1] <= ymax
                    and zmin <= v1[2] <= zmax
                    and xmin <= v2[0] <= xmax
                    and ymin <= v2[1] <= ymax
                    and zmin <= v2[2] <= zmax
                ):
                    inside_exclude = True
                    break
            if inside_exclude:
                continue

        full_edge = (v1, v2, first_normal, second_normal)
        profile = {"top": top_type, "side": side_type, "bottom": bottom_type}[
            _edge_position(full_edge)
        ]
        selected_edges[edge] = (full_edge, profile)
        cut_obj = modify_edge(
            profile,
            full_edge,
            size=size,
            overhang=overhang,
            flip_on_top=flip_on_top,
            segments=segments,
        )
        to_cut.append(cut_obj)

    o = difference(obj, *to_cut)

    if decorator is not None:
        o = decorate_vertices(
            obj,
            o,
            vertices,
            inner_edges + outer_edges,
            selected_edges,
            decorator,
            size=size,
            overhang=overhang,
            flip_on_top=flip_on_top,
            segments=segments,
        )
    return o.simplify()


def decorate_vertices(
    original,
    modified,
    vertices,
    classified_edges,
    selected_edges,
    decorator,
    *,
    size,
    overhang,
    flip_on_top,
    segments,
):
    """Replace selected three-edge corners using a registered decorator."""
    func = _decorators[decorator]
    incident = defaultdict(list)
    for edge, length, _, _, _ in classified_edges:
        for vertex in edge:
            incident[vertex].append((edge, length))

    corners = {
        vertex: edges
        for vertex, edges in incident.items()
        if len(edges) == 3 and all(edge in selected_edges for edge, _ in edges)
    }
    is_builtin_corner_decorator = func in (_spherical_corner, _geodesic_corner)
    if is_builtin_corner_decorator:
        for vertex, edges in corners.items():
            for edge, length in edges:
                other = edge[0] if edge[1] == vertex else edge[1]
                required = size * (2 if other in corners else 1)
                if length + 1e-8 * max(1.0, length) < required:
                    raise ValidationError(
                        "corner decoration regions overlap or exceed an edge"
                    )

    cutters, patches = [], []
    for vertex, edges in corners.items():
        corner_flip = flip_on_top
        if corner_flip is None:
            corner_flip = all(
                selected_edges[edge][1] not in ("comma", "bezier", "elliptic")
                for edge, _ in edges
            )
        cutter, patch = func(
            vertices[vertex],
            tuple(selected_edges[edge] for edge, _ in edges),
            original=original,
            modified=modified,
            size=size,
            overhang=overhang,
            flip_on_top=corner_flip,
            segments=segments,
        )
        cutters.append(cutter)
        patches.append(patch)
    if not cutters:
        return modified
    if is_builtin_corner_decorator:
        for index, cutter in enumerate(cutters):
            bounds = cutter.bounding_box()
            for other in cutters[:index]:
                other_bounds = other.bounding_box()
                if (
                    all(
                        bounds[axis] < other_bounds[axis + 3]
                        and other_bounds[axis] < bounds[axis + 3]
                        for axis in range(3)
                    )
                    and intersect(cutter, other).volume() > 1e-8 * size**3
                ):
                    raise ValidationError("corner decoration regions overlap")
    result = union(difference(modified, *cutters), *patches)
    if func is _spherical_corner and any(
        all(selected_edges[edge][1] == "fillet" for edge, _ in edges)
        for edges in corners.values()
    ):
        # Reset Boolean face boundaries without losing per-face colors.
        from .utilities import _obj3d_from_colored_mesh

        mesh = result.mo.to_mesh64()
        colors = [
            Obj3d.color_map.get(original_id)
            for index, original_id in enumerate(mesh.run_original_id)
            for _ in range(mesh.run_index[index] // 3, mesh.run_index[index + 1] // 3)
        ]
        result = _obj3d_from_colored_mesh(
            mesh.vert_properties, mesh.tri_verts, colors
        ).simplify()
    return result


def _spherical_corner(
    corner, edges, *, original, modified, size, overhang, flip_on_top, segments
):
    """Build the spherical corner replacement."""
    return _rounded_corner(
        corner,
        edges,
        original=original,
        modified=modified,
        size=size,
        overhang=overhang,
        flip_on_top=flip_on_top,
        segments=segments,
        ball_factory=(
            _fillet_sphere
            if all(profile == "fillet" for _, profile in edges)
            else sphere
        ),
    )


def _fillet_sphere(radius, segments):
    """Use the straight fillet's circle coordinates at all three seams."""
    circumference = [
        (
            0.0 if abs(x) < radius * 1e-12 else x,
            0.0 if abs(y) < radius * 1e-12 else y,
        )
        for x, y in circle(radius, segments).to_paths()[0]
    ]
    rings = sorted(
        ((x, z) for x, z in circumference if x > 0),
        key=lambda point: point[1],
    )
    vertices = [(0, 0, -radius)]
    vertices.extend(
        (radial * x / radius, radial * y / radius, z)
        for radial, z in rings
        for x, y in circumference
    )
    north = len(vertices)
    vertices.append((0, 0, radius))
    faces = [(0, 1 + (index + 1) % segments, 1 + index) for index in range(segments)]
    for row in range(len(rings) - 1):
        for index in range(segments):
            a = 1 + row * segments + index
            b = 1 + row * segments + (index + 1) % segments
            faces.extend(((a, b, b + segments), (a, b + segments, a + segments)))
    faces.extend(
        (
            north,
            1 + (len(rings) - 1) * segments + index,
            1 + (len(rings) - 1) * segments + (index + 1) % segments,
        )
        for index in range(segments)
    )
    return polyhedron(vertices, faces, check="batch")


def _geodesic_corner(
    corner, edges, *, original, modified, size, overhang, flip_on_top, segments
):
    """Build the geodesic-sphere corner replacement."""
    return _rounded_corner(
        corner,
        edges,
        original=original,
        modified=modified,
        size=size,
        overhang=overhang,
        flip_on_top=flip_on_top,
        segments=segments,
        ball_factory=_half_geodesic_sphere,
    )


def _half_geodesic_sphere(radius, segments):
    """Return the positive-X half of a geodesic sphere centered at the origin."""
    half_space = cuboid((radius, 2 * radius, 2 * radius)).translate(
        (0, -radius, -radius)
    )
    return intersect(geodesic_sphere(radius, segments), half_space)


def _profile_corner_section(profile, size, segments, flip_on_top, top):
    profile_func = _profiles[profile][1]
    if profile_func is None:
        raise ValidationError(f"{profile} corners require a 2D edge profile")
    paths = profile_func(size=size, overhang=0, segments=segments).to_paths()
    if not paths:
        raise ValidationError(f"{profile} edge profile has no corner boundary")
    boundary = [
        (x + size / 2, z + size / 2)
        for x, z in paths[0]
        if abs(x + size / 2) > 1e-7 * size or abs(z + size / 2) > 1e-7 * size
    ]
    boundary.sort(key=lambda point: point[1], reverse=True)
    if top and not flip_on_top:
        return (
            [(0, 0), (size, 0)]
            + [(size - z, size - x) for x, z in reversed(boundary)]
            + [(0, size)]
        )
    return [(0, 0)] + [(size - x, size - z) for x, z in boundary] + [(0, size)]


def _profile_radial_extent(direction, section):
    u, v = direction
    best = None
    for point, next_point in zip(section, section[1:] + section[:1]):
        dx = next_point[0] - point[0]
        dy = next_point[1] - point[1]
        denominator = u * dy - v * dx
        if abs(denominator) < 1e-12:
            continue
        extent = (point[0] * dy - point[1] * dx) / denominator
        fraction = (point[0] * v - point[1] * u) / denominator
        if extent >= 0 and -1e-9 <= fraction <= 1 + 1e-9:
            best = extent if best is None else max(best, extent)
    if best is None:
        raise ValidationError("profile corner boundary must enclose its center")
    return best


def _profile_geodesic_sphere(radius, segments, section):
    vertices, faces = geodesic_sphere(radius, segments).to_verts_and_faces()
    mapped_vertices = []
    for x, y, z in vertices:
        length = math.sqrt(x * x + y * y + z * z)
        radial = math.hypot(x, y)
        extent = _profile_radial_extent((radial / length, abs(z) / length), section)
        scale = extent / length
        mapped_vertices.append((x * scale, y * scale, z * scale))
    return polyhedron(mapped_vertices, faces, check="batch")


def _rounded_corner(
    corner,
    edges,
    *,
    original,
    modified,
    size,
    overhang,
    flip_on_top,
    segments,
    ball_factory,
):
    """Build a circular, comma, or profile-matched corner replacement."""
    _validate_profile_dimensions(size, overhang)
    normals = []
    for edge, _ in edges:
        for normal in edge[2:]:
            if not any(Vec3.dot(normal, existing) > 1 - 1e-7 for existing in normals):
                normals.append(normal)
    if len(normals) != 3 or any(
        abs(Vec3.dot(normals[i], normals[j])) > 1e-6
        for i in range(len(normals))
        for j in range(i)
    ):
        raise ValidationError(
            "spherical and geodesic corners require three perpendicular faces"
        )
    all_fillet = all(profile == "fillet" for _, profile in edges)
    profile_corner = None
    is_comma = False
    horizontal = [normal for normal in normals if abs(abs(normal[2]) - 1) < 1e-6]
    sides = sorted(normal for normal in normals if abs(normal[2]) < 1e-6)
    if all_fillet:
        axes = (
            (*sides, horizontal[0])
            if len(horizontal) == 1 and len(sides) == 2
            else tuple(sorted(normals))
        )
    else:
        if len(horizontal) != 1 or len(sides) != 2:
            raise ValidationError(
                "profile corners require a horizontal face and vertical sides"
            )
        side_edges = [
            (edge, profile) for edge, profile in edges if _edge_position(edge) == "side"
        ]
        rim_edges = [
            (edge, profile) for edge, profile in edges if _edge_position(edge) != "side"
        ]
        rim_profiles = {profile for _, profile in rim_edges}
        if len(side_edges) != 1 or side_edges[0][1] != "fillet" or len(rim_edges) != 2:
            raise ValidationError(
                "profile corners require fillet sides and two matching rim edges"
            )
        if len(rim_profiles) != 1:
            raise ValidationError("profile corner rim edges must use the same profile")
        rim_profile = rim_profiles.pop()
        if rim_profile in ("bezier", "elliptic"):
            profile_corner = rim_profile
        elif rim_profile == "comma":
            is_comma = True
        else:
            raise ValidationError(
                "profile corners require comma, bezier, or elliptic rim edges"
            )
        axes = (*sides, horizontal[0])
    center = tuple(corner[i] - size * sum(axis[i] for axis in axes) for i in range(3))
    matrix = tuple((axes[0][i], axes[1][i], axes[2][i], center[i]) for i in range(3))
    corner_box = cube(size).transform(matrix)
    if difference(corner_box, original).volume() > 1e-8 * size**3:
        raise ValidationError("the corner region must be inside the original object")
    if profile_corner is None:
        shape = ball_factory(size, segments)
    else:
        section = _profile_corner_section(
            profile_corner, size, segments, flip_on_top, horizontal[0][2] > 0
        )
        if ball_factory is sphere:
            shape = polygon([section]).revolve(segments=segments)
        else:
            shape = _profile_geodesic_sphere(size, segments, section)
    shape = shape.transform(matrix)
    if is_comma:
        sqrt2 = math.sqrt(2)
        taper = cone(
            size * (1 - 1 / sqrt2),
            size * (sqrt2 - 1),
            size / sqrt2,
            segments=segments,
        )
        if axes[2][2] > 0 and not flip_on_top:
            # Keep the side-facing tapers inside the vertical fillet.
            first = taper.rotate((0, -90, 0)).translate((size, 0, 0)).transform(matrix)
            second = taper.rotate((90, 0, 0)).translate((0, size, 0)).transform(matrix)
            shape = union(shape, intersect(union(first, second), modified))
        else:
            taper = taper.rotate((180, 0, 0)).translate((0, 0, size)).transform(matrix)
            shape = union(shape, taper)
    return corner_box, intersect(corner_box, shape, original)


_decorators: dict[str, Callable[..., tuple[Obj3d, Obj3d]]] = {
    "spherical": _spherical_corner,
    "geodesic": _geodesic_corner,
}


def register_decorator_for_edge_modification(
    decorator_name: str, func: Callable[..., tuple[Obj3d, Obj3d]]
) -> None:
    """Register or replace a named corner decorator."""
    if not isinstance(decorator_name, str) or not decorator_name:
        raise ValueError("decorator_name must be a non-empty string")
    if not callable(func):
        raise TypeError("decorator must be callable")
    _decorators[decorator_name] = func


def modify_edge(
    mod_type: str,
    edge: tuple[
        tuple[float, float, float],
        tuple[float, float, float],
        tuple[float, float, float],
        tuple[float, float, float],
    ],
    size: float,
    overhang=1e-5,
    flip_on_top: bool | None = None,
    segments: int = -1,
) -> Obj3d:
    """
    Modify a single edge of an object.
    This is a low-level function used internally by `modify_edges`.
    """
    o = position_cutter(
        make_cutter(mod_type, edge, size, overhang, flip_on_top, segments),
        edge=edge,
        size=size,
    )
    return o


def _orient_cutter(cutter, edge):
    start, end, first_normal, second_normal = edge
    edge_direction = Vec3.sub(end, start)
    local_z = Vec3.cross(edge_direction, Vec3.neg(first_normal))
    # The second face can lie on either side of local Z; mirror if needed.
    if Vec3.dot(local_z, second_normal) > 0:
        cutter = cutter.mirror((0, 0, 1))
    return cutter


def _fillet_cylinder(edge, size, segments=-1):
    start, end, _, _ = edge
    length = Vec3.distance(start, end)
    # Opposite the triangle's right-angle vertex, the circle is tangent to both faces.
    cylinder_cut = (
        cylinder(length, size, segments=segments, center=True)
        .rotate((0, 90, 0))
        .translate((0, size / 2, size / 2))
    )
    return cylinder_cut


def _vertical_edge(edge):
    direction = Vec3.sub(edge[1], edge[0])
    length = Vec3.length(direction)
    if length == 0:
        raise ValueError("edge endpoints must be distinct")
    return math.hypot(direction[0], direction[1]) <= length * 1e-10


def _edge_position(edge):
    """Classify an edge as "top", "side" (vertical), or "bottom".

    Top means neither adjacent outward normal points down and at least one
    points up in world Z. Any other non-vertical edge is a bottom edge.
    """
    if _vertical_edge(edge):
        return "side"
    first_normal, second_normal = edge[2:]
    if (
        max(first_normal[2], second_normal[2]) > 1e-10
        and min(first_normal[2], second_normal[2]) >= -1e-10
    ):
        return "top"
    return "bottom"


def _swap_profile(edge, flip_on_top):
    first_normal, second_normal = edge[2:]
    if first_normal[2] == second_normal[2]:
        swap = tuple(first_normal) < tuple(second_normal)
    else:
        swap = first_normal[2] < second_normal[2]
    on_top = _edge_position(edge) == "top"
    return swap != (flip_on_top and on_top)


def _validate_profile_dimensions(size, overhang):
    if not math.isfinite(size) or size <= 0:
        raise ValueError("size must be finite and positive")
    if not math.isfinite(overhang) or overhang < 0:
        raise ValueError("overhang must be finite and non-negative")


def _profile_cutter(edge, size, overhang, flip_on_top, angles, arc_steps):
    """Sweep sampled fillet-to-tangent profiles along the edge."""
    length = Vec3.distance(edge[0], edge[1])
    swap = _swap_profile(edge, flip_on_top)
    vertices = []
    for section, angle in enumerate(angles):
        x = length * (section / (len(angles) - 1) - 0.5)
        join_x = size * (1 - math.cos(angle))
        join_y = size * (1 - math.sin(angle))
        bottom_x = join_x + join_y * math.tan(angle)
        points = [(-overhang, -overhang)]
        if overhang:
            points.append((bottom_x + overhang * math.tan(angle), -overhang))
        points.append((bottom_x, 0))
        points.extend(
            (
                size * (1 - math.cos(angle * i / arc_steps)),
                size * (1 - math.sin(angle * i / arc_steps)),
            )
            for i in range(arc_steps, -1, -1)
        )
        if overhang:
            points.append((-overhang, size))
        for a, b in points:
            if swap:
                a, b = b, a
            vertices.append((x, a - size / 2, b - size / 2))

    count = len(points)
    faces = []
    end = (len(angles) - 1) * count
    for i in range(1, count - 1):
        faces.append((0, i + 1, i))
        faces.append((end, end + i, end + i + 1))
    # Keep the same world-space diagonals if the edge endpoints are reversed.
    reverse = tuple(edge[1]) < tuple(edge[0])
    for section in range(len(angles) - 1):
        for i in range(count):
            a = section * count + i
            b = section * count + (i + 1) % count
            c = b + count
            d = a + count
            if reverse:
                faces.extend(((a, b, d), (b, c, d)))
            else:
                faces.extend(((a, b, c), (a, c, d)))
    if swap:
        faces = [(a, c, b) for a, b, c in faces]
    return polyhedron(vertices, faces, check="batch")


def _cutter_profile(cutter, size, overhang, segments=None):
    """Slice the 3D cutter into its local face-normal coordinates."""
    edge = ((-size, 0, 0), (size, 0, 0), (0, -1, 0), (0, 0, -1))
    kwargs = {} if segments is None else {"segments": segments}
    shape = cutter(edge, size=size, overhang=overhang, **kwargs)
    return shape.transform(((0, 1, 0, 0), (0, 0, 1, 0), (1, 0, 0, 0))).slice(0)


def bevel_2d(size=2.0, overhang=1e-5, segments=-1):
    # segments is accepted for the uniform profile interface; a bevel has no arcs.
    return _cutter_profile(bevel_3d, size, overhang)


def bevel_3d(edge, size=2.0, overhang=1e-5, *, flip_on_top=True, segments=-1):
    """Build a 45-degree bevel cutter with legs of length size."""
    _validate_profile_dimensions(size, overhang)
    start, end, _, _ = edge
    half_length = Vec3.distance(start, end) / 2
    reach = size / 2 + overhang
    # The triangular cross-section's diagonal stays on y + z = 0 as it grows.
    vertices = [
        (-half_length, -reach, -reach),
        (-half_length, reach, -reach),
        (-half_length, -reach, reach),
        (half_length, -reach, -reach),
        (half_length, reach, -reach),
        (half_length, -reach, reach),
    ]
    faces = [
        (0, 2, 1),
        (3, 4, 5),
        (0, 1, 4),
        (0, 4, 3),
        (1, 2, 5),
        (1, 5, 4),
        (2, 0, 3),
        (2, 3, 5),
    ]
    return polyhedron(vertices, faces, check="batch")


def comma_2d(size=2.0, overhang=1e-5, segments=-1):
    return _cutter_profile(comma_3d, size, overhang, segments)


def comma_3d(edge, size=2.0, overhang=1e-5, flip_on_top=False, segments=-1):
    """Build a printable fillet, optionally flipping it on top-facing edges.

    Top-facing means neither outward normal points down and at least one points
    up in world Z.
    """
    start, end, _, _ = edge
    length = Vec3.distance(start, end)
    cutter = bevel_3d(edge, size, overhang)
    if segments == -1:
        segments = Config.get_default_segments()
    # Round up so the 45-degree arc endpoint lands on a cylinder vertex.
    segments = ((segments + 7) // 8) * 8
    cylinder_cut = _fillet_cylinder(edge, size, segments)

    join = size * (1 - 1 / math.sqrt(2))
    extent = 3 * size + overhang
    bottom = -size - overhang
    points = [
        (join, join),
        (2 * join - bottom, bottom),
        (extent, bottom),
        (extent, extent),
        (join, extent),
    ]
    if _swap_profile(edge, flip_on_top):
        points = [(y, x) for x, y in points]
    points = [(x - size / 2, y - size / 2) for x, y in points]
    wedge = (
        polygon([points])
        .extrude(length)
        .translate((0, 0, -length / 2))
        .rotate((90, 0, 90))
    )
    return difference(cutter, cylinder_cut, wedge)


def fillet_2d(size=2.0, overhang=1e-5, segments=-1):
    return _cutter_profile(fillet_3d, size, overhang, segments)


def fillet_3d(edge, size=2.0, overhang=1e-5, segments=-1, *, flip_on_top=True):
    """Build a fillet cutter by removing a cylinder from the bevel."""
    return difference(
        bevel_3d(edge, size, overhang), _fillet_cylinder(edge, size, segments)
    )


def elliptic_2d(size=2.0, overhang=1e-5, segments=-1):
    """Return a printable quarter-ellipse edge-profile section."""
    _validate_profile_dimensions(size, overhang)
    if segments == -1:
        segments = Config.get_default_segments()
    if not isinstance(segments, int) or segments < 3:
        raise ValueError("segments must be an integer of at least 3")

    width = size * (2 - math.sqrt(2))
    steps = max(8, math.ceil(segments / 8))
    points = [(-overhang, -overhang)]
    if overhang:
        points.append((width + overhang, -overhang))
    points.append((width, 0))
    points.extend(
        (
            width * (1 - math.cos(math.pi * i / (2 * steps))),
            size * (1 - math.sin(math.pi * i / (2 * steps))),
        )
        for i in range(steps - 1, -1, -1)
    )
    if overhang:
        points.append((-overhang, size))
    points = [(x - size / 2, z - size / 2) for x, z in points]
    return polygon([points])


def elliptic_3d(edge, size=2.0, overhang=1e-5, flip_on_top=False, segments=-1):
    """Build a printable quarter-ellipse cutter."""
    _validate_profile_dimensions(size, overhang)
    start, end, first_normal, second_normal = edge
    length = Vec3.distance(start, end)
    if not math.isfinite(length) or length <= 0:
        raise ValueError("edge length must be finite and positive")
    shape = elliptic_2d(size=size, overhang=overhang, segments=segments)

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


def bezier_2d(size=2.0, overhang=1e-5, segments=-1):
    """Return a printable cubic-Bezier edge-profile section."""
    _validate_profile_dimensions(size, overhang)
    if segments == -1:
        segments = Config.get_default_segments()
    if not isinstance(segments, int) or segments < 3:
        raise ValueError("segments must be an integer of at least 3")

    width = size * (2 - math.sqrt(2))
    w = width / size
    steps = max(8, math.ceil(segments / 8))
    points = [(-overhang, -overhang)]
    if overhang:
        points.append((width + overhang, -overhang))
    points.append((width, 0))
    points.extend(
        (
            size * ((3 * w - 1) * t**2 + (1 - 2 * w) * t**3),
            size * (1 - t),
        )
        for t in (i / steps for i in range(steps - 1, -1, -1))
    )
    if overhang:
        points.append((-overhang, size))
    points = [(x - size / 2, z - size / 2) for x, z in points]
    return polygon([points])


def bezier_3d(edge, size=2.0, overhang=1e-5, flip_on_top=False, segments=-1):
    """Build a printable cubic-Bezier cutter."""
    _validate_profile_dimensions(size, overhang)
    start, end, first_normal, second_normal = edge
    length = Vec3.distance(start, end)
    if not math.isfinite(length) or length <= 0:
        raise ValueError("edge length must be finite and positive")
    shape = bezier_2d(size=size, overhang=overhang, segments=segments)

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


def sawtooth_2d(size=2.0, overhang=1e-5, segments=-1):
    """Return a representative section of the varying 3D sawtooth."""
    return _cutter_profile(sawtooth_3d, size, overhang, segments)


def sawtooth_3d(edge, size=2.0, overhang=1e-5, flip_on_top=True, segments=-1):
    """Vary the transition from 22.5 to 45 degrees, with pitch about size."""
    _validate_profile_dimensions(size, overhang)
    if segments == -1:
        segments = Config.get_default_segments()
    length = Vec3.distance(edge[0], edge[1])
    samples_per_tooth = 8
    steps = samples_per_tooth * max(1, math.ceil(length / size))
    angles = [
        3 * math.pi / 16 + math.pi / 16 * math.cos(2 * math.pi * i / samples_per_tooth)
        for i in range(steps + 1)
    ]
    # The profile arc spans at most 45 degrees, 1/8 of a full circle.
    arc_steps = max(1, math.ceil(segments / 8))
    return _profile_cutter(edge, size, overhang, flip_on_top, angles, arc_steps)


def triple_bevel_2d(size=2.0, overhang=1e-5, segments=-1):
    # segments is accepted for the uniform profile interface; facets are fixed.
    return _cutter_profile(triple_bevel_3d, size, overhang)


def triple_bevel_3d(edge, size=2.0, overhang=1e-5, flip_on_top=True, segments=-1):
    """Approximate the upper fillet with two facets and a 45-degree tangent."""
    _validate_profile_dimensions(size, overhang)
    return _profile_cutter(edge, size, overhang, flip_on_top, (math.pi / 4,) * 2, 2)


_profiles: dict[
    str, tuple[Callable[..., Obj3d] | None, Callable[..., Obj2d] | None]
] = {
    "bevel": (bevel_3d, bevel_2d),
    "bezier": (bezier_3d, bezier_2d),
    "chamfer": (bevel_3d, bevel_2d),
    "comma": (comma_3d, comma_2d),
    "elliptic": (elliptic_3d, elliptic_2d),
    "fillet": (fillet_3d, fillet_2d),
    "sawtooth": (sawtooth_3d, sawtooth_2d),
    "triple_bevel": (triple_bevel_3d, triple_bevel_2d),
}


def register_profile_for_edge_modification(
    profile_name: str,
    func_3d: Callable[..., Obj3d] | None,
    func_2d: Callable[..., Obj2d] | None,
) -> None:
    """Register or replace a named pair of straight-edge and rim cutters."""
    if not isinstance(profile_name, str) or not profile_name:
        raise ValueError("profile_name must be a non-empty string")
    if func_3d is None and func_2d is None:
        raise ValueError("at least one profile function must be provided")
    if any(func is not None and not callable(func) for func in (func_3d, func_2d)):
        raise TypeError("profile functions must be callable or None")
    _profiles[profile_name] = (func_3d, func_2d)


def make_cutter(
    mod_type,
    edge,
    size=2.0,
    overhang=1e-5,
    flip_on_top: bool | None = None,
    segments=-1,
):
    profile_func = _profiles.get(mod_type, (None, None))[0]
    if profile_func is None:
        raise ValueError(f"Unknown cutter type: {mod_type}")
    if flip_on_top is None:
        flip_on_top = mod_type not in ("comma", "bezier", "elliptic")
    return profile_func(
        edge, size=size, overhang=overhang, flip_on_top=flip_on_top, segments=segments
    )


def position_cutter(cutter, edge, size=2.0):
    """Align the cutter to the edge and its adjacent faces, then translate it."""
    start, end, first_normal, second_normal = edge
    edge_vector = Vec3.sub(end, start)
    if Vec3.length(edge_vector) == 0:
        raise ValueError("edge endpoints must be distinct")
    direction = Vec3.normalize(edge_vector)
    cutter = _orient_cutter(cutter, edge)
    # For perpendicular faces, the cutter origin is half the size inward from each.
    center = Vec3.sub(
        Vec3.mul(Vec3.add(start, end), (0.5, 0.5, 0.5)),
        Vec3.mul(Vec3.add(first_normal, second_normal), (size / 2,) * 3),
    )

    axis = Vec3.cross((1, 0, 0), direction)
    axis_length = Vec3.length(axis)
    if axis_length == 0:
        # Parallel or antiparallel to X: Z is a valid axis for either 0 or 180 degrees.
        axis = (0, 0, 1)
    else:
        axis = Vec3.normalize(axis)
    angle = math.atan2(axis_length, direction[0])
    cutter = quaternion_rotate(cutter, axis, math.degrees(angle))

    # Apply the same rotation to local Y using Rodrigues' formula, then roll it
    # around the edge until it points inward from the first face.
    cosine, sine = math.cos(angle), math.sin(angle)
    y_axis = (0, 1, 0)
    rotated_y = Vec3.add(
        Vec3.add(
            Vec3.mul(y_axis, (cosine,) * 3),
            Vec3.mul(Vec3.cross(axis, y_axis), (sine,) * 3),
        ),
        Vec3.mul(axis, (Vec3.dot(axis, y_axis) * (1 - cosine),) * 3),
    )
    inward = Vec3.neg(first_normal)
    roll = math.atan2(
        Vec3.dot(direction, Vec3.cross(rotated_y, inward)), Vec3.dot(rotated_y, inward)
    )
    cutter = quaternion_rotate(cutter, direction, math.degrees(roll))
    return cutter.translate(center)


def quaternion_rotate(
    obj: Obj3d, axis: tuple[float, float, float], degrees: float
) -> Obj3d:
    """Return a rotated object, leaving the original unchanged.

    Parameters:
        obj: The piecad 3D object to rotate.
        axis: Three finite direction components (x, y, z), not angles.
            The vector must be nonzero and need not be normalized. The
            rotation axis passes through the origin.
        degrees: A finite, signed rotation angle in degrees. Positive
            angles follow the right-hand rule around the axis.

    Returns:
        A new piecad 3D object.

    Raises:
        ValueError: If the angle or axis is non-finite, or the axis does
            not have exactly three components or is zero.
    """
    if not math.isfinite(degrees):
        raise ValueError("degrees must be finite")
    if len(axis) != 3 or not all(math.isfinite(component) for component in axis):
        raise ValueError("axis must contain three finite components")

    # Scale first to avoid overflow or underflow when normalizing extreme axes.
    scale = max(abs(component) for component in axis)
    if scale == 0:
        raise ValueError("axis must be nonzero")
    scaled_axis = tuple(component / scale for component in axis)
    length = math.hypot(*scaled_axis)
    # Reduce full turns before evaluating the quaternion's half-angle.
    half_angle = math.radians(math.fmod(degrees, 360)) / 2
    sine = math.sin(half_angle)
    w = math.cos(half_angle)
    x, y, z = (component / length * sine for component in scaled_axis)

    # Convert the unit quaternion to a 3x4 affine rotation about the origin.
    matrix = (
        (1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 0),
        (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), 0),
        (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y), 0),
    )
    return obj.transform(matrix)
