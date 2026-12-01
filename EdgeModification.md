# Edge Modification

Edge modification cuts a shape along an object's outside edges. It works best
on top and bottom edges, vertical side edges, and circular rims where the two
faces meet at 90 degrees. Other angles may not work well.

```python
from piecad import cuboid, cylinder

box = cuboid((20, 20, 20)).modify_edges("bevel", size=2)
can = cylinder(20, 10).modify_circular_edges(
    "fillet", origin=(0, 0, 20), radius=10, size=2
)
```

`modify_edges` selects straight edges. Use `modify_edge` to select one by its
endpoints. Use `modify_circular_edges` for a complete circular or elliptical
rim in the XY plane; set `outward=False` for the rim of a hole. See the
[API documentation](https://briansturgill.github.io/Piecad/#piecad.Obj3d.modify_edges)
for edge selection and other options.

You can choose different profiles for top, side, and bottom edges with a tuple,
such as `("bevel", "fillet", "comma")`. Some built-in names are shortcuts:
`"fillet"` means `("fillet", "fillet", "elliptic")`, `"bezier"` means
`("bezier", "fillet", "bezier")`, and `"elliptic"` means
`("elliptic", "fillet", "elliptic")`. `"comma"`, `"triple_bevel"`, and
`"sawtooth"` use `"fillet"` on the sides.

For straight edges, `flip_on_top` mirrors asymmetric profiles on top-facing
edges. If omitted, it is `False` for `comma`, `bezier`, and `elliptic`, and
`True` for other profiles.
In a tuple, the default is chosen for each edge's profile; pass an explicit
boolean to override it for all profiles.

For an example inside Piecad, see
[`rounded_cuboid`](https://briansturgill.github.io/Piecad/primitives_3d.html#piecad.primitives_3d.rounded_cuboid)
and click **Expand source code**.

## Round corners

Add `decorator="spherical"` to round corners where three selected edges meet.
Use `decorator="geodesic"` for a faceted version built from half geodesic spheres.

```python
box = cuboid((24, 24, 24)).modify_edges(
    "fillet", size=6, decorator="spherical"
)

geodesic_box = cuboid((24, 24, 24)).modify_edges(
    "fillet", size=6, decorator="geodesic"
)
```

Both decorators replace a corner with a rounded patch. The geodesic decorator
uses a geodesic sphere mesh to create a faceted patch.
For comma edges, both add a 45-degree slope, including when `flip_on_top` is
`False`. They support filleted sides and fillet, comma, bezier, or elliptic top
and bottom edges, not bevel, sawtooth, or triple bevel edges. Comma corners
must have a horizontal face and vertical sides. All three faces must meet at right angles, and corner
regions must not overlap. Only corners whose three edges pass the
`modify_edges` filters are changed. For either built-in decorator, `segments`
is rounded up to at least 64 and to a multiple of 8 for both the edges and
corners, to reduce visible seams.

Bezier and elliptic edges use profile-matched corner patches automatically:
the spherical decorator revolves the selected profile, while the geodesic
decorator maps a geodesic mesh to that profile. Fillet and comma retain their
existing corner geometry.

At fillet-only corners, spherical patches use the same circle samples as the
straight fillets. Their coincident planar seams are simplified while preserving
face colors, avoiding collapsed triangles in the rounded cuboid's GLB export.

## Profiles

- **bevel** or **chamfer**: a flat, 45-degree cut.
- **fillet**: a rounded cut.
- **bezier**: a printable cubic-Bezier cut.
- **elliptic**: a quarter-ellipse cut with the same curvature direction as
  fillet, with a narrower footprint.
- **comma**: a rounded cut that ends in a 45-degree slope.
- **triple_bevel**: like comma, but with three flat sections instead of a curve.
- **sawtooth**: a rounded cut whose slope changes along the edge. On a
  circular rim it uses one fixed section of that shape.

## Advanced features

You can register your own profile. A profile is a cutter: Piecad subtracts it
from the object.

The 3D function takes `edge` and the keywords `size`, `overhang`,
`flip_on_top`, and `segments`. `edge` contains the two endpoints followed by
the two outward face normals. Return an `Obj3d` in these **local** coordinates:

- The cutter runs along X, from `-length/2` to `length/2`, where `length` is
  the distance between the endpoints.
- In the Y/Z cross-section, the object's edge is at
  `(Y, Z) = (-size/2, -size/2)`. Its two faces run along
  `Y = -size/2` and `Z = -size/2`; material lies toward increasing Y and Z.
- The origin `(0, 0, 0)` lines up with the edge's midpoint along X and is
  `size/2` inward from each face. It is not necessarily the center of the
  cutter's shape.

Build the cutter in this same position for every edge. Piecad mirrors, rotates,
and moves it into place. `overhang` extends the cutter past the faces to avoid
gaps; `segments` controls curved detail. For an asymmetric cutter, you can use
`edge` and `flip_on_top` to choose which face gets each side of the profile.

The 2D function takes the keywords `size`, `overhang`, and `segments`. Return
an `Obj2d` using the same cross-section: its X and Y coordinates correspond
to the 3D cutter's Y and Z. Piecad positions and revolves it around the rim.

This example makes a triangular cut for both straight edges and rims:

```python
from piecad import Vec3, cuboid, polygon, register_profile_for_edge_modification

def triangle_2d(size, overhang, segments):
    reach = size / 2 + overhang
    return polygon([[(-reach, -reach), (reach, -reach), (-reach, reach)]])

def triangle_3d(edge, size, overhang, flip_on_top, segments):
    length = Vec3.distance(edge[0], edge[1])
    return (triangle_2d(size, overhang, segments)
            .extrude(length).translate((0, 0, -length / 2))
            .rotate((90, 0, 90)))

register_profile_for_edge_modification("triangle", triangle_3d, triangle_2d)
box = cuboid((20, 20, 20)).modify_edges("triangle", size=2)
```

Use `None` instead of a function if the profile only works for straight edges
or only for rims. A custom name used with `modify_edges` applies to top, side,
and bottom; a tuple can mix it with other profiles. Registering an existing
name replaces its functions. Built-in shortcut rules still apply.

### Custom corner decorators

Register a function with `register_decorator_for_edge_modification(name, func)`,
then pass its name as `decorator`. The function receives:

- `corner`: the original vertex position.
- `edges`: three `(edge, profile_name)` pairs. Each edge contains its two
  endpoints followed by its two outward face normals.
- Keyword arguments `original`, `modified`, `size`, `overhang`, `flip_on_top`,
  and `segments`. `modified` has had its edges cut, but not its corners.
  When `flip_on_top` is omitted, the decorator receives `False` if any of the
  corner's edges use `comma`, `bezier`, or `elliptic`, and `True` otherwise.

Return `(remove, add)`, two `Obj3d` objects in world coordinates. Piecad removes
all the returned regions from the modified object, then adds all replacements.
The same `modified` object is passed to every corner function. Registering an
existing name replaces its function.

### User-added edge profiles

A profile is a pair of functions: a 2D cross-section for circular or elliptical
rims and a 3D cutter for straight edges. Both functions use the `size`,
`overhang`, and `segments` arguments. The 3D function also receives `edge` and
`flip_on_top`.

The experiment in
[`experiments/printable_fillet.py`](/home/brian/work/Piecad/experiments/printable_fillet.py)
shows how to make several printable curves with one profile factory. The example
below keeps only the parabolic section. It validates the dimensions and segment
count, gives the profile the same height and bottom footprint, and creates the
cutter in the local coordinates described above.

```python
def make_parabola_profile():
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
        drop = 2 * (size - width)

        def curve(t):
            return (drop * t**2 / 2, size - drop * t)

        steps = max(8, math.ceil(segments / 8))
        points = [(-overhang, -overhang)]
        if overhang:
            points.append((width + overhang, -overhang))
        points.append((width, 0))
        points.extend(curve(i / steps) for i in range(steps, -1, -1))
        if overhang:
            points.append((-overhang, size))
        return polygon([[(x - size / 2, z - size / 2) for x, z in points]])

    def profile_3d(
        edge, size=2.0, overhang=1e-5, flip_on_top=True, segments=-1
    ):
        start, end, first_normal, second_normal = edge
        length = Vec3.distance(start, end)
        if not math.isfinite(length) or length <= 0:
            raise ValueError("edge length must be finite and positive")
        shape = profile_2d(
            size=size, overhang=overhang, segments=segments
        )

        if first_normal[2] == second_normal[2]:
            swap = tuple(first_normal) < tuple(second_normal)
        else:
            swap = first_normal[2] < second_normal[2]
        vertical = (
            math.hypot(end[0] - start[0], end[1] - start[1])
            <= length * 1e-10
        )
        top = (
            not vertical
            and max(first_normal[2], second_normal[2]) > 1e-10
            and min(first_normal[2], second_normal[2]) >= -1e-10
        )
        if swap != (flip_on_top and top):
            shape = shape.transform(((0, 1, 0), (1, 0, 0)))

        return (
            shape.extrude(length)
            .translate((0, 0, -length / 2))
            .rotate((90, 0, 90))
        )

    return profile_3d, profile_2d


register_profile_for_edge_modification(
    "parabola", *make_parabola_profile()
)
```

Use the registered name with a tuple or as a shorthand only when it has been
registered for all three positions:

```python
box = cuboid((30, 20, 10)).modify_edges(
    ("parabola", "fillet", "parabola"),
    size=3,
    segments=64,
)
```

### User-added corner decorator

A custom corner decorator replaces all three-edge corner regions with geometry
that matches registered edge profiles. The decorator receives `corner` and three
`(edge, profile_name)` pairs. It should validate the corner, make a cutter
region as `(remove, add)`, and keep the replacement inside the original object.

The experiment decorator demonstrates the printable-profile pattern:

1. It collects the unique face normals and separates vertical side edges from
   horizontal top or bottom edges.
2. It requires an axis-aligned, right-angle corner with a fillet on all three
   side profiles and matching top and bottom profile names.
3. It requires segments of at least 64 divisible by 8 and incident edges of at
   least twice the profile size.
4. It creates a profile section, revolves it in the corner axes, and intersects
   the result with the corner box and original object.

The core of the decorator is:

```python
def profile_corner(
    corner, edges, *, original, modified, size, overhang, flip_on_top, segments
):
    if segments < 64 or segments % 8:
        raise ValidationError(
            "profile corners require segments of at least 64, divisible by 8"
        )

    normals = []
    side_edges, rim_edges = [], []
    for edge, profile in edges:
        for normal in edge[2:]:
            if not any(
                Vec3.dot(normal, existing) > 1 - 1e-7
                for existing in normals
            ):
                normals.append(normal)
        direction = Vec3.sub(edge[1], edge[0])
        length = Vec3.length(direction)
        if length + 1e-8 * max(1.0, length) < 2 * size:
            raise ValidationError("profile corner regions may overlap")
        if math.hypot(direction[0], direction[1]) <= length * 1e-10:
            side_edges.append(profile)
        else:
            rim_edges.append(profile)

    horizontal = [
        normal for normal in normals
        if abs(abs(normal[2]) - 1) < 1e-6
    ]
    sides = sorted(
        normal for normal in normals
        if abs(normal[2]) < 1e-6
    )
    if (
        len(normals) != 3
        or len(horizontal) != 1
        or len(sides) != 2
        or any(
            abs(Vec3.dot(a, b)) > 1e-6
            for i, a in enumerate(normals)
            for b in normals[i + 1:]
        )
    ):
        raise ValidationError(
            "profile corners require perpendicular horizontal and vertical faces"
        )
    if any(
        sum(abs(value) > 1e-10 for value in normal) != 1
        for normal in normals
    ):
        raise ValidationError("profile corners require axis-aligned faces")
    if (
        side_edges != ["fillet"]
        or len(rim_edges) != 2
        or rim_edges[0] != rim_edges[1]
        or rim_edges[0] != "parabola"
    ):
        raise ValidationError(
            "profile corners require fillet sides and matching parabolic profiles"
        )

    axes = (*sides, horizontal[0])
    center = tuple(
        corner[i] - size * sum(axis[i] for axis in axes)
        for i in range(3)
    )
    matrix = tuple(
        (axes[0][i], axes[1][i], axes[2][i], center[i])
        for i in range(3)
    )
    corner_box = cube(size).transform(matrix)
    if difference(corner_box, original).volume() > 1e-8 * size**3:
        raise ValidationError(
            "profile corner region must be inside the original object"
        )

    profile = make_parabola_profile()[1](
        size=size, overhang=0, segments=segments
    )
    boundary = [
        (x + size / 2, z + size / 2)
        for x, z in profile.to_paths()[0]
        if abs(x + size / 2) > 1e-7 * size
        or abs(z + size / 2) > 1e-7 * size
    ]
    boundary.sort(key=lambda point: point[1], reverse=True)
    if horizontal[0][2] > 0 and not flip_on_top:
        section = (
            [(0, 0), (size, 0)]
            + [(size - z, size - x) for x, z in reversed(boundary)]
            + [(0, size)]
        )
    else:
        section = (
            [(0, 0)]
            + [(size - x, size - z) for x, z in boundary]
            + [(0, size)]
        )
    shape = polygon([section]).revolve(
        segments=segments
    ).transform(matrix)
    return corner_box, intersect(corner_box, shape, original)


register_decorator_for_edge_modification(
    "profile_corner", profile_corner
)
```

Pass the registered decorator name to `modify_edges`:

```python
box = cuboid((30, 20, 10)).modify_edges(
    ("parabola", "fillet", "parabola"),
    size=3,
    segments=64,
    decorator="profile_corner",
    flip_on_top=False,
)
```

The decorator example is deliberately more restrictive than the built-in
spherical and geodesic decorators. It validates edge lengths, matching profile
names, face alignment, corner-box placement, and segment resolution so an
unsupported object produces a clear `ValidationError` instead of invalid mesh
geometry.

### Standalone printable-profile demo

The following complete program can be saved beside an existing Piecad script and
run directly. It registers a parabolic edge profile and the matching corner
decorator, exports a labeled `parabola.3mf`, and opens it in Piecad's viewer.

```python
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


def make_profile():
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
        drop = 2 * (size - width)

        def curve(t):
            return (drop * t**2 / 2, size - drop * t)

        steps = max(8, math.ceil(segments / 8))
        points = [(-overhang, -overhang)]
        if overhang:
            points.append((width + overhang, -overhang))
        points.append((width, 0))
        points.extend(curve(i / steps) for i in range(steps, -1, -1))
        if overhang:
            points.append((-overhang, size))
        return polygon([
            [(x - size / 2, z - size / 2) for x, z in points]
        ])

    def profile_3d(
        edge, size=2.0, overhang=1e-5,
        flip_on_top=True, segments=-1
    ):
        start, end, first_normal, second_normal = edge
        length = Vec3.distance(start, end)
        if not math.isfinite(length) or length <= 0:
            raise ValueError("edge length must be finite and positive")
        shape = profile_2d(
            size=size, overhang=overhang, segments=segments
        )

        if first_normal[2] == second_normal[2]:
            swap = tuple(first_normal) < tuple(second_normal)
        else:
            swap = first_normal[2] < second_normal[2]
        vertical = (
            math.hypot(end[0] - start[0], end[1] - start[1])
            <= length * 1e-10
        )
        top = (
            not vertical
            and max(first_normal[2], second_normal[2]) > 1e-10
            and min(first_normal[2], second_normal[2]) >= -1e-10
        )
        if swap != (flip_on_top and top):
            shape = shape.transform(((0, 1, 0), (1, 0, 0)))

        return (
            shape.extrude(length)
            .translate((0, 0, -length / 2))
            .rotate((90, 0, 90))
        )

    return profile_3d, profile_2d


profile = make_profile()


def profile_corner(
    corner, edges, *, original, modified, size, overhang, flip_on_top, segments
):
    if segments < 64 or segments % 8:
        raise ValidationError(
            "profile corners require segments of at least 64, divisible by 8"
        )
    normals = []
    side_edges, rim_edges = [], []
    for edge, profile in edges:
        for normal in edge[2:]:
            if not any(
                Vec3.dot(normal, existing) > 1 - 1e-7
                for existing in normals
            ):
                normals.append(normal)
        direction = Vec3.sub(edge[1], edge[0])
        length = Vec3.length(direction)
        if length + 1e-8 * max(1.0, length) < 2 * size:
            raise ValidationError("profile corner regions may overlap")
        if math.hypot(direction[0], direction[1]) <= length * 1e-10:
            side_edges.append(profile)
        else:
            rim_edges.append(profile)

    horizontal = [
        normal for normal in normals
        if abs(abs(normal[2]) - 1) < 1e-6
    ]
    sides = sorted(
        normal for normal in normals
        if abs(normal[2]) < 1e-6
    )
    if (
        len(normals) != 3
        or len(horizontal) != 1
        or len(sides) != 2
        or any(
            abs(Vec3.dot(a, b)) > 1e-6
            for i, a in enumerate(normals)
            for b in normals[i + 1:]
        )
    ):
        raise ValidationError(
            "profile corners require perpendicular horizontal and vertical faces"
        )
    if any(
        sum(abs(value) > 1e-10 for value in normal) != 1
        for normal in normals
    ):
        raise ValidationError("profile corners require axis-aligned faces")
    if (
        side_edges != ["fillet"]
        or len(rim_edges) != 2
        or rim_edges[0] != rim_edges[1]
        or rim_edges[0] != "parabola"
    ):
        raise ValidationError(
            "profile corners require fillet sides and matching parabolic profiles"
        )

    axes = (*sides, horizontal[0])
    center = tuple(
        corner[i] - size * sum(axis[i] for axis in axes)
        for i in range(3)
    )
    matrix = tuple(
        (axes[0][i], axes[1][i], axes[2][i], center[i])
        for i in range(3)
    )
    corner_box = cube(size).transform(matrix)
    if difference(corner_box, original).volume() > 1e-8 * size**3:
        raise ValidationError(
            "profile corner region must be inside the original object"
        )

    profile_2d = profile[1]
    profile_section = profile_2d(
        size=size, overhang=0, segments=segments
    )
    boundary = [
        (x + size / 2, z + size / 2)
        for x, z in profile_section.to_paths()[0]
        if abs(x + size / 2) > 1e-7 * size
        or abs(z + size / 2) > 1e-7 * size
    ]
    boundary.sort(key=lambda point: point[1], reverse=True)
    if horizontal[0][2] > 0 and not flip_on_top:
        section = (
            [(0, 0), (size, 0)]
            + [(size - z, size - x) for x, z in reversed(boundary)]
            + [(0, size)]
        )
    else:
        section = (
            [(0, 0)]
            + [(size - x, size - z) for x, z in boundary]
            + [(0, size)]
        )
    shape = polygon([section]).revolve(
        segments=segments
    ).transform(matrix)
    return corner_box, intersect(corner_box, shape, original)


if __name__ == "__main__":
    register_profile_for_edge_modification("parabola", *profile)
    register_decorator_for_edge_modification(
        "profile_corner", profile_corner
    )

    dimensions = (30, 20, 10)
    edge_size = 3
    example = cuboid(dimensions).modify_edges(
        ("parabola", "fillet", "parabola"),
        size=edge_size,
        segments=64,
        decorator="profile_corner",
        flip_on_top=False,
    )
    label = text(5, "parabola", 0)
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
        .translate(
            (dimensions[0] / 2, dimensions[1] / 2, dimensions[2])
        )
    )
    example = union(example, label)
    save("parabola.3mf", example)
    view(example, "parabola")
    view_all_now()
```
