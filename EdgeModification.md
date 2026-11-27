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
`"fillet"` means `("fillet", "fillet", "comma")`, and `"comma"`, `"faceted"`,
and `"sawtooth"` use `"fillet"` on the sides.

For an example inside Piecad, see
[`rounded_cuboid`](https://briansturgill.github.io/Piecad/primitives_3d.html#piecad.primitives_3d.rounded_cuboid)
and click **Expand source code**.

## Profiles

- **bevel** or **chamfer**: a flat, 45-degree cut.
- **fillet**: a rounded cut.
- **comma**: a rounded cut that ends in a 45-degree slope.
- **faceted**: like comma, but with flat faces instead of a smooth curve.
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