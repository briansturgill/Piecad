"""
"Easy as Pie" CAD (Piecad)

It is my opinionated view of what a good, simple CAD API should look like.

For many years I used [OpenSCAD](https://www.openscad.org),
but the functional language it uses was often a hindrance, and its speed
was poor.

Piecad is based on [Manifold](https://github.com/elalish/manifold).
Manifold incorporates [Clipper2](https://github.com/AngusJohnson/Clipper2) for 2D objects.
It also uses [`quickhull`](https://github.com/akuukka/quickhull) for 3d convex hulls.
You can see Manifold's web site for other packages that are used.

See the [file](https://raw.githubusercontent.com/briansturgill/Piecad/refs/heads/main/pyproject.toml) for more packages that we use.


## Piecad Version

<iframe width="100%" height="250" src="examples/version.html"></iframe>

"""

from __future__ import annotations as _annotations
import manifold3d as _m
import math
import trimesh
from .trigonometry import tan, cos, sin
from .lin_math import Vec3, Vec2, Mat3, Geom
from collections import namedtuple as _namedtuple


class ValidationError(Exception):
    """
    Exception class for errors detected in arguments to **piecad**
    functions and methods.
    """

    def __init__(self, message):
        super().__init__(message)


from ._color import _parse_color

__version__ = "2.1.7"


def version() -> str:
    "Piecad version"
    return __version__


class Obj3d:
    """
    Wrapper class for "Manifolds", which are 3D graphical objects.

    Attributes:
        mo The Manifold::Manifold object used by manifold3d.
    """

    color_map = {}

    def __init__(self, o: object = None) -> None:
        if o == None:
            o = _m.Manifold().as_original()
        self.mo = o

    def bounding_box(self) -> tuple[float, float, float, float, float, float]:
        """
        Return the bounding box of this object.

        Return a tuple: (left, front, bottom, right, back, top) which represents
        a cuboid that would exactly contain this object.

        It can be broken up like this: `x1, y1, z1, x2, y2, z2 = obj.bounding_box()`
        """
        return self.mo.bounding_box()

    def center(
        self,
        axes: tuple[bool, bool, bool] = (True, True, True),
        at: tuple[float, float, float] = (0, 0, 0),
    ) -> Obj3d:
        """
        Center the object on each of the `True` axes.

        Parameter `at` specifies the point to center on.

        """
        xmin, ymin, zmin, xmax, ymax, zmax = self.bounding_box()
        mid_x = (xmax - xmin) / 2 + xmin
        mid_y = (ymax - ymin) / 2 + ymin
        mid_z = (zmax - zmin) / 2 + zmin
        new_x = 0
        new_y = 0
        new_z = 0
        if axes[0]:
            new_x = at[0] - mid_x
        if axes[1]:
            new_y = at[1] - mid_y
        if axes[2]:
            new_z = at[2] - mid_z
        o3 = self.translate((new_x, new_y, new_z))
        return o3

    def color(self, cspec: tuple[int, int, int] | str) -> Obj3d:
        """
        Assign the given color to this object.</summary>

        Parameters:

            The `cspec` parameter has 3 formats:

            *   A tuple of RGB color values, where each value is between
                0 and 255. Such as: `(255, 128, 0)`

            * A string beginning with "#" followed by 6 hex digits
                representing RGB. Such as "#FF00FF"
            * A string that is one of the basic or extended CSS color names.
              For a list of color names see: [Color keywords](https://www.w3.org/wiki/CSS/Properties/color/keywords)
        """
        mo = self.mo.as_original()
        Obj3d.color_map[mo.original_id()] = _parse_color(cspec)
        return Obj3d(mo)

    def corner(
        self,
        at: tuple[float, float, float] = (0, 0, 0),
    ) -> Obj3d:
        """
        Move the bounding box minimum corner to (0, 0, 0).

        Parameter `at` specifies an alternate point to move the corner to.
        """
        xmin, ymin, zmin, xmax, ymax, zmax = self.bounding_box()
        new_x = at[0] - xmin
        new_y = at[1] - ymin
        new_z = at[2] - zmin
        o3 = self.translate((new_x, new_y, new_z))
        return o3

    def decompose(self) -> list[Obj3d]:
        """
        Decompose this object into a list of topologically disjoint objects.

        """
        ml = self.mo.decompose()
        l = []
        for m in ml:
            l.append(Obj3d(m))
        return l

    def is_empty(self) -> bool:
        """
        Is this object empty?

        """
        return self.mo.is_empty()

    def minkowski_difference(self, other: Obj3d) -> Obj3d:
        """
        Return the minkowski_sum of this object and other.
        The mikowski_sum is formed by sweeping the other object along the boundary of this object
        subtracting it.
        """
        return Obj3d(self.mo.minkowski_difference(other.mo))

    def minkowski_sum(self, other: Obj3d) -> Obj3d:
        """
        Return the minkowski_sum of this object and other.
        The mikowski_sum is formed by sweeping the other object along the bound of this object
        adding it.

        <iframe width="100%" height="250" src="examples/minkowski_sum.html"></iframe>
        """
        return Obj3d(self.mo.minkowski_sum(other.mo))

    def mirror(self, axes: tuple[bool, bool, bool]) -> Obj3d:
        """
        Mirror this object around the given axes.

        To understand this, pretend you are holding you right hand up in front of a mirror.
        Consider the hand in mirror the original image.
        Mirror over the x axis and you will get an image to the left that looks like a left hand.
        Mirror over the y axis and you will get an image like the back of the hand you are holding up.
        Mirror over the x and y axes and you will get an image like the back of a left hand.
        For the Z axis it's the same, but each hand is upside down.

        From a mathematical standpoint, mirroring negates all points on each selected axis.

        """
        uv = [0, 0, 0]
        if axes[0]:
            uv[0] = 1
        if axes[1]:
            uv[1] = 1
        if axes[2]:
            uv[2] = 1
        return Obj3d(self.mo.mirror(uv))

    def miter_cut(
        self, cut_angle: float, cut_point: tuple[float, float, float]
    ) -> tuple[Obj3d, Obj3d]:
        """
        This works similarly to a miter saw.
        It cuts this object into two parts using a plane defined by the `cut_angle` and `cut_point`.
        Cut_angle is in degrees, and cut_point is a point through which the cut plane passes.
        The cut is parallel to the Y axis, with the angle defining the slope of the cut.
        The two parts are returned as a tuple of Obj3d objects.
        The returned order is the one with the least x, or then the least z, or then the least volume.
        """

        _chkNum("cut_angle", cut_angle)
        if cut_angle < -90 or cut_angle > 90:
            raise ValidationError(
                "Parameter cut_angle must be between -90 and 90 degrees."
            )

        _chkV3("cut_point", cut_point)
        for value in cut_point:
            _chkNum("cut_point", value)

        # A direction vector in the X-Z plane at cut_angle.
        cut_direction = (cos(cut_angle), 0.0, sin(cut_angle))

        # The plane is parallel to the Y-axis.
        y_direction = (0.0, 1.0, 0.0)

        # Plane normal.
        normal = Vec3.cross(y_direction, cut_direction)

        # Plane equation:
        #     normal · point + offset = 0
        # The plane passes through cut_point.
        offset = Vec3.dot(normal, cut_point)

        first, second = self.mo.split_by_plane(normal, offset)
        fxmin, fymin, fzmin, fxmax, fymax, fzmax = first.bounding_box()
        sxmin, symin, szmin, sxmax, symax, szmax = second.bounding_box()
        # Minimums closer than epsilon are ties, so numerical noise cannot decide the order.
        if not near_eq(fxmin, sxmin):
            first_is_first = fxmin < sxmin
        elif not near_eq(fzmin, szmin):
            first_is_first = fzmin < szmin
        else:
            first_is_first = first.volume() <= second.volume() + Const.epsilon
        if first_is_first:
            return Obj3d(first), Obj3d(second)
        else:
            return Obj3d(second), Obj3d(first)

    def modify_circular_edges(
        self,
        mod_type: str,
        origin: tuple[float, float, float],
        radius: float | tuple[float, float],
        outward: bool = True,
        size: float = 4.0,
        overhang: float = 1e-5,
        segments: int = -1,
    ) -> Obj3d:
        """
        Modify a circular or elliptical rim in the XY plane.

        `origin` is the rim's center, including its Z height. `radius` is
        either a circle radius or the pair of X and Y radii of an ellipse.
        Set `outward` to `False` for the rim of a hole. The material side
        above or below the rim is determined from the mesh. The rim must be
        complete, regularly segmented, and join horizontal and vertical faces;
        its segments and rotation are matched by the cutter.

        `mod_type` is a single profile name and `size` and `overhang` have
        the same meaning as in `modify_edges`, which describes each profile.
        An elliptical cutter is made by scaling a circular one, so its
        profile width scales along Y. For an outside rim, the X radius must
        exceed `size` plus `overhang`. The circular sawtooth
        uses a fixed representative section of the varying straight-edge sawtooth.
        A rim that cannot be uniquely identified raises `ValueError`.

        `segments` controls the resolution of curved profile arcs, such as
        the fillet arc; `-1` uses the configured default. It does not affect
        the cutter's revolution, which always matches the rim's own
        segmentation.
        """
        from ._edge_modification import _profiles

        _chkIn(
            "mod_type",
            mod_type,
            [name for name, (_, func) in _profiles.items() if func is not None],
        )
        if segments == -1:
            segments = Config.get_default_segments()
        _chkGE("segments", segments, 3)

        from ._edge_modification import modify_circular_edges as _modify_circular_edges

        return _modify_circular_edges(
            self,
            mod_type,
            origin,
            radius,
            outward,
            size=size,
            overhang=overhang,
            segments=segments,
        )

    def modify_edge(
        self,
        edge: tuple[tuple[float, float, float], tuple[float, float, float]],
        mod_type: str,
        size: float = 4.0,
        min_edge_length: float = 2.0,
        overhang: float = 1e-5,
        flip_on_top: bool | None = None,
        segments: int = -1,
    ) -> Obj3d:
        """
        Modify the specified edge using the specified modification type.

        Somewhat EXPERIMENTAL - interface could change in future releases.

        The `edge` parameter is a tuple of two points, specifying the `(start, end)` of the edge to be modified.

        The modification type (`mod_type`) is a single profile name, applied
        to the edge whatever its position; `modify_edges` describes each
        profile.

        The `size` parameter specifies the size or radius of the shape that will be applied to the edges.

        The `min_edge_length` parameter specifies the minimum length of edges to consider for modification.
        This is useful in avoiding the modification of circular objects. Circular edges often modify poorly.
        See modify_circular_edges() for handling circular edges specifically.

        The `overhang`, `flip_on_top`, and `segments` parameters have the
        same meaning as in `modify_edges`.
        """
        from ._edge_modification import _profiles

        _chkIn(
            "mod_type",
            mod_type,
            [name for name, (func, _) in _profiles.items() if func is not None],
        )
        if segments == -1:
            segments = Config.get_default_segments()
        _chkGE("segments", segments, 3)

        from ._edge_modification import modify_edges as _modify_edges

        start, end = edge
        delta = Const.epsilon
        bounds = (
            min(start[0], end[0]) - delta,
            min(start[1], end[1]) - delta,
            min(start[2], end[2]) - delta,
            max(start[0], end[0]) + delta,
            max(start[1], end[1]) + delta,
            max(start[2], end[2]) + delta,
        )

        return _modify_edges(
            self,
            (mod_type, mod_type, mod_type),
            size=size,
            min_edge_length=min_edge_length,
            angle_range=(
                0,
                180,
            ),  # Disable, assume that user has wisely chosen edges to include.
            include=[bounds],
            exclude=None,
            overhang=overhang,
            flip_on_top=flip_on_top,
            segments=segments,
        )

    def modify_edges(
        self,
        mod_type: str | tuple[str, str, str],
        size: float = 4.0,
        min_edge_length: float = 2.0,
        angle_range: tuple[float, float] = (85, 95),
        include: list[tuple[float, float, float, float, float, float]] = None,
        exclude: list[tuple[float, float, float, float, float, float]] = None,
        overhang: float = 1e-5,
        flip_on_top: bool | None = None,
        segments: int = -1,
        decorator: str | None = None,
    ) -> Obj3d:
        """
        Modify the edges of an `Obj3d` by applying the specified modification type.

        Somewhat EXPERIMENTAL - interface could change in future releases.

        The modification type (`mod_type`) selects the edge profile:
        If a tuple of three strings is provided, they represent (top, side, bottom) edge profiles.
        A single string is a short hand for a profile that is commonly used.
        - "fillet": ("fillet", "fillet", "elliptic")
        - "bezier": ("bezier", "fillet", "bezier")
        - "elliptic": ("elliptic", "fillet", "elliptic")
        - "bevel": ("bevel", "bevel", "bevel")
        - "chamfer": ("chamfer", "chamfer", "chamfer")
        - "comma": ("comma", "fillet", "comma")
        - "triple_bevel": ("triple_bevel", "fillet", "triple_bevel")
        - "sawtooth": ("sawtooth", "fillet", "sawtooth")
        A user-registered profile name uses that profile for all three positions.
        See `register_profile_for_edge_modification`.

        Profiles:
        - `fillet`: a rounded, circular profile.
        - `bezier`: a printable cubic-Bezier profile.
        - `elliptic`: a printable quarter-ellipse profile.
        - `chamfer` or `bevel`: a straight 45-degree cut; these are aliases.
        - `comma`: a circular arc joined to a 45-degree tangent.
        - `triple_bevel`: two flat facets approximating a circular arc, joined to
          a 45-degree tangent.
        - `sawtooth`: an arc joined to a tangent whose transition angle varies
          periodically from 22.5 to 45 degrees along the edge.

        Each straight edge is classified as top, side (vertical), or bottom
        from its direction and adjacent face normals, and is cut with the
        matching profile from the tuple. Circular and elliptical edges use a
        revolved profile; see `modify_circular_edges` for details.

        The `size` parameter specifies the size or radius of the shape that will be applied to the edges.

        The `min_edge_length` parameter specifies the minimum length of edges to consider for modification.
        This is useful in avoiding the modification of circular objects. Circular edges often modify poorly.
        See modify_circular_edges() for handling circular edges specifically.

        The `angle_range` parameter specifies the range of angles (in degrees) for edges to be
        considered for filleting. (The angle is between the two faces adjacent to the edge.)
        The further one gets from 90 degrees, the more likely that difficulties may arise during
        the modification process.

        The `include` and `exclude` parameters allow you to specify which edges should be filleted or ignored.
        By default, all outward-facing edges of the object will be filleted.
        Both the `include` and `exclude` lists are "bounding boxes" that define the regions of
        space in which edges will be considered for filleting or ignored.
        Each bounding box is a sextuple of the form `(xmin, ymin, zmin, xmax, ymax, zmax)`.
        Only edges that have both endpoints within the bounding boxes are selected.
        If the include list is provided, only the edges selected in the list will be filleted.
        If the exclude list is provided, the edges selected in the list will be ignored.
        The exclude list always takes precedence over the include list.

        The `overhang` parameter extends each cutter slightly past the
        adjacent faces to avoid artifacts between coplanar surfaces; it
        rarely needs changing.

        The `flip_on_top` parameter affects only the asymmetric `comma`,
        `bezier`, `elliptic`, `triple_bevel`, and `sawtooth` profiles. When `True`, the profile is
        mirrored on top-facing edges (where neither adjacent normal points
        down and at least one points up). If omitted, it defaults to `False`
        for `comma`, `bezier`, and `elliptic`, and `True` for other profiles. For a profile tuple, the
        default is selected independently for each edge.

        The `segments` parameter controls the resolution of curved cutter
        arcs, such as the fillet cylinder; `-1` uses the configured default.

        Set `decorator="spherical"` or `decorator="geodesic"` to round selected
        three-edge corners. This requires fillet sides and fillet, comma,
        bezier, or elliptic top and bottom edges. Only corners where all three edges are selected are
        decorated. The geodesic decorator uses a geodesic sphere mesh for each
        corner patch. Bezier and elliptic edges use profile-matched patches;
        fillet and comma retain their existing corner geometry. For either
        built-in decorator, `segments` is rounded up to at least 64 and to a
        multiple of 8 for both edges and corners.
        See `register_decorator_for_edge_modification` for custom decorators.
        """
        from ._edge_modification import (
            _decorators,
            _profiles,
            _geodesic_corner,
            _spherical_corner,
            _validate_profile_dimensions,
            bezier_2d,
            bezier_3d,
            comma_3d,
            elliptic_2d,
            elliptic_3d,
            fillet_3d,
        )

        builtin_corner_decorators = (_spherical_corner, _geodesic_corner)
        profile_names = [
            name for name, (func, _) in _profiles.items() if func is not None
        ]
        shorthands = {
            "fillet": ("fillet", "fillet", "elliptic"),
            "bezier": ("bezier", "fillet", "bezier"),
            "bevel": ("bevel", "bevel", "bevel"),
            "chamfer": ("chamfer", "chamfer", "chamfer"),
            "comma": ("comma", "fillet", "comma"),
            "elliptic": ("elliptic", "fillet", "elliptic"),
            "triple_bevel": ("triple_bevel", "fillet", "triple_bevel"),
            "sawtooth": ("sawtooth", "fillet", "sawtooth"),
        }
        if isinstance(mod_type, str):
            _chkIn("mod_type", mod_type, profile_names)
            mod_type = shorthands.get(mod_type, (mod_type,) * 3)
            for profile in mod_type:
                _chkIn("mod_type", profile, profile_names)
        else:
            mod_type = tuple(mod_type)
            if len(mod_type) != 3:
                raise ValidationError(
                    "Parameter mod_type must be a profile name or a (top, side, bottom) tuple"
                )
            for profile in mod_type:
                _chkIn("mod_type", profile, profile_names)
        if decorator is not None:
            _chkIn("decorator", decorator, list(_decorators))
            if _decorators[decorator] in builtin_corner_decorators and (
                mod_type[1] != "fillet"
                or mod_type[0] not in ("fillet", "comma", "bezier", "elliptic")
                or mod_type[2] not in ("fillet", "comma", "bezier", "elliptic")
            ):
                raise ValidationError(
                    "spherical and geodesic require fillet sides and fillet, "
                    "comma, bezier, or elliptic top and bottom edges"
                )
            if _decorators[decorator] in builtin_corner_decorators and (
                _profiles["fillet"][0] is not fillet_3d
                or ("comma" in mod_type and _profiles["comma"][0] is not comma_3d)
                or (
                    "bezier" in mod_type
                    and (
                        _profiles["bezier"][0] is not bezier_3d
                        or _profiles["bezier"][1] is not bezier_2d
                    )
                )
                or (
                    "elliptic" in mod_type
                    and (
                        _profiles["elliptic"][0] is not elliptic_3d
                        or _profiles["elliptic"][1] is not elliptic_2d
                    )
                )
            ):
                raise ValidationError(
                    "spherical and geodesic require the built-in edge profiles"
                )
            if _decorators[decorator] in builtin_corner_decorators:
                _validate_profile_dimensions(size, overhang)
        if segments == -1:
            segments = Config.get_default_segments()
        _chkGE("segments", segments, 3)
        if (
            decorator is not None
            and _decorators[decorator] in builtin_corner_decorators
        ):
            segments = ((max(segments, 64) + 7) // 8) * 8

        from ._edge_modification import modify_edges as _modify_edges

        return _modify_edges(
            self,
            mod_type,
            size=size,
            min_edge_length=min_edge_length,
            angle_range=angle_range,
            include=include,
            exclude=exclude,
            overhang=overhang,
            flip_on_top=flip_on_top,
            segments=segments,
            decorator=decorator,
        )

    def num_faces(self) -> int:
        """
        The number of faces in this object.

        This is useful in unit testing shapes.

        It is very difficult to check that a shape is correct, but knowing that a correct
        number of faces is present goes a long way to making sure things are healthy.
        """
        return self.mo.num_tri()

    def num_verts(self) -> int:
        """
        The number of vertices in this object.

        This is useful in unit testing shapes.

        It is very difficult to check that a shape is correct, but knowing that a correct
        number of vertices is present goes a long way to making sure things are healthy.
        """
        return self.mo.num_vert()

    def piecut(
        self, start_angle=0, end_angle=90, both=False
    ) -> Obj3d | tuple[Obj3d, Obj3d]:
        """
        Cut a wedge out of this object.

        It returns a copy of this object minus the wedge.

        Or if `both` is `True` it returns a tuple of the object minus the wedge and the object intersected with the wedge.

        """
        if end_angle < start_angle:
            end_angle = end_angle + 360.0
        if end_angle - start_angle >= 360.0:
            raise ValidationError(
                "Parameters start_angle and end_angle must be less than 360 degrees apart."
            )
        x1, y1, z1, x2, y2, z2 = self.bounding_box()
        c_x = (x2 + x1) / 2.0
        c_y = (y2 + y1) / 2.0
        c_z = (z2 + z1) / 2.0
        rad = max(z2 - z1, x2 - x1, y2 - y1) * 4
        h = z2 - z1
        pts = []
        if end_angle - start_angle != 180.0:
            pts.append((c_x, c_y))
        pts.append((rad * cos(start_angle) + c_x, rad * sin(start_angle) + c_y))
        ang = 90 + start_angle
        while ang < end_angle:
            pts.append((rad * cos(ang) + c_x, rad * sin(ang) + c_y))
            ang = ang + 90
        pts.append((rad * cos(end_angle) + c_x, rad * sin(end_angle) + c_y))
        cutter = Obj3d(_m.Manifold.extrude(_m.CrossSection([pts]), h)).translate(
            (0, 0, z1)
        )
        if both:
            o2, o1 = self.split(cutter)
            return (o1, o2)
        o3 = difference(self, cutter)
        return o3

    def project(self) -> Obj2d:
        """
        Return a Obj2d representing this object's "shadow" on the x-y plane.

        """
        return Obj2d(self.mo.project())

    def resize(
        self, sizes: list[tuple[float | None, float | None, float | None]]
    ) -> Obj3d:
        """
        Resize this object to a specific size on each axis.

        If an axis size is specified as zero, it is automatically calculated by a specified size to
        maintain the same size ratio between the two sizes.

        If an axis size is specified as `None`, no change is made to that axis.
        """
        _chkV3("sizes", sizes)
        if (
            (sizes[0] == None or sizes[0] == 0)
            and (sizes[1] == None or sizes[1] == 0)
            and (sizes[2] == None or sizes[2] == 0)
        ):
            return self.scale((1, 1, 1))

        min_x, min_y, min_z, max_x, max_y, max_z = self.bounding_box()
        self_sizes = [max_x - min_x, max_y - min_y, max_z - min_z]

        auto = False
        for i in range(len(sizes)):
            if sizes[i] == 0:
                auto = True
                break
        sf = [1, 1, 1]
        scale = 1
        scaled_cnt = 0
        for i in range(len(sizes)):
            if sizes[i] == None:
                continue
            if sizes[i] == 0:
                continue
            scale = sf[i] = sizes[i] / self_sizes[i]
            scaled_cnt = scaled_cnt + 1
        if auto and scaled_cnt != 1:
            raise ValidationError(
                "If you're using auto, then only one size can be specified."
            )
        for i in range(len(sizes)):
            if sizes[i] == 0:
                sf[i] = scale
        return self.scale(sf)

    def rotate(self, degrees: list[float, float, float]) -> Obj3d:
        """
        Rotate this object by the given degrees for each axis.

        """
        _chkV3("degrees", degrees)
        return Obj3d(self.mo.rotate(degrees))

    def scale(self, factors: list[float, float, float]) -> Obj3d:
        """
        Scale this object by the given factors.

        If you want no change, use `1.0`, that means 100% (thus unchanged).
        """
        _chkV3("factors", factors)
        return Obj3d(self.mo.scale(factors))

    def simplify(self, tolerance: float = 0) -> Obj3d:
        """
        Return a simplified version of this object.

        Using a tolerance of 0 means that the current tolerance will be used.
        """
        _chkGE("tolerance", tolerance, 0)
        return Obj3d(self.mo.simplify(tolerance))

    def slice(self, height: float) -> Obj2d:
        """
        Like `project`, but rather than the bottom, project at the given height.

        """
        _chkGE("height", height, 0)
        return Obj2d(self.mo.slice(height))

    def split(self, cutter: Obj3d) -> Obj3d:
        """
        This performs difference and intersection operations between this object and the cutter more efficiently.

        The return value is `(inter_obj, diff_obj)`.

        """
        ret = self.mo.split(cutter.mo)
        return (Obj3d(ret[0]), Obj3d(ret[1]))

    def surface_area(self) -> float:
        """
        The surface area of this Obj3d.
        """
        return self.mo.surface_area()

    def to_verts_and_faces(
        self, np: bool = False
    ) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
        """
        Return a pair containing a list of vertices and a list of faces for this object.

        Manifold3d uses numpy arrays to avoid an array copy. For most uses, python lists of tuples are
        more efficient. However, if you are using numpy for further processing, you may want to set `np=True`,
        to preserve the arrays as numpy arrays.
        Numpy is faster at vectorizable operations, but is often 10x slower for smaller operations such as `cross` and `dot`,
        so you may want to do timing tests.

        """
        import struct

        mesh = self.mo.to_mesh64()
        if mesh.vert_properties.shape[1] > 3:
            vertices = mesh.vert_properties[:, :3]
        else:
            vertices = mesh.vert_properties
        if np:
            return (vertices, mesh.tri_verts)

        v = list(struct.iter_unpack("=ddd", vertices))
        f = list(struct.iter_unpack("=qqq", mesh.tri_verts))
        return (v, f)

    def transform(
        self,
        matrix3x4: tuple[
            tuple[float, float, float, float],
            tuple[float, float, float, float],
            tuple[float, float, float, float],
            tuple[float, float, float, float],
        ],
    ) -> Obj3d:
        """
        Transform this object with the given affine transformation matrix.

        If you don't know what this is, you probably don't need it.
        """
        if (
            len(matrix3x4) != 3
            or len(matrix3x4[0]) != 4
            or len(matrix3x4[1]) != 4
            or len(matrix3x4[2]) != 4
        ):
            raise ValueError("Improperly sized 3x4 matrix.")

        return Obj3d(self.mo.transform(matrix3x4))

    def translate(self, offsets: list[float, float, float]) -> Obj3d:
        """
        Translate (move) this object by the given offsets.
        """
        _chkV3("offsets", offsets)
        return Obj3d(self.mo.translate(offsets))

    def volume(self) -> float:
        """
        The volume of this Obj3d.
        """
        return self.mo.volume()


class Obj2d:
    """
    Wrapper class for "CrossSections", which are 2D graphical objects.

    Attributes:
        mo The Manifold::CrossSection object used by manifold3d.
    """

    def __init__(self, o: object = None, color=None) -> None:
        if o == None:
            o = _m.CrossSection()
        self.mo = o
        self._color = color

    def area(self) -> float:
        """
        The area of this Obj2d.
        """
        return self.mo.area()

    def bounding_box(self) -> tuple[float, float, float, float]:
        """
        Return the bounding box of this object.

        Return a tuple: (left, bottom, right, top) which represents
        a rectangle that would exactly contain this object.

        It can be broken up like this: `x1, y1, x2, y2 = obj.bounding_box()`
        """
        return self.mo.bounds()

    def center(
        self, axes: tuple[bool, bool] = (True, True), at: tuple[float, float] = (0, 0)
    ) -> Obj2d:
        """
        Center the object on each of the `True` axes.

        Parameter `at` specifies the point to center on.

        """
        xmin, ymin, xmax, ymax = self.bounding_box()
        mid_x = (xmax - xmin) / 2 + xmin
        mid_y = (ymax - ymin) / 2 + ymin
        new_x = 0
        new_y = 0
        if axes[0]:
            new_x = at[0] - mid_x
        if axes[1]:
            new_y = at[1] - mid_y
        o2 = self.translate((new_x, new_y))
        o2._color = self._color
        return o2

    def color(self, cspec: tuple[int, int, int] | str) -> Obj2d:
        """
        Assign the given color to this object.</summary>

        Parameters:

            The `cspec` parameter has 3 formats:

            *   A tuple of RGB color values, where each value is between
                0 and 255. Such as: `(255, 128, 0)`

            * A string beginning with "#" followed by 6 hex digits
                representing RGB. Such as "#FF00FF"
            * A string that is one of the basic or extended CSS color names.
              For a list of color names see: [Color keywords](https://www.w3.org/wiki/CSS/Properties/color/keywords)
        """
        return Obj2d(self.mo, _parse_color(cspec))

    def corner(self, at: tuple[float, float] = (0, 0)) -> Obj2d:
        """
        Move the bounding box minimum corner to (0, 0).

        Parameter `at` specifies an alternate point to move the corner to.
        """
        xmin, ymin, xmax, ymax = self.bounding_box()
        new_x = at[0] - xmin
        new_y = at[1] - ymin
        o2 = self.translate((new_x, new_y))
        o2._color = self._color
        return o2

    def decompose(self) -> list[Obj2d]:
        """
        Decompose this object into a list of topologically disjoint objects.

        """
        ml = self.mo.decompose()
        l = []
        for m in ml:
            l.append(Obj2d(m, color=self._color))
        return l

    def is_empty(self) -> bool:
        """
        Is this object empty?
        """
        return self.mo.is_empty()

    def extrude(self, height: int) -> Obj3d:
        """
        Extrude this object into a Obj3d of the given height.
        """
        o3 = Obj3d(_m.Manifold.extrude(self.mo, height))
        return o3

    # Next two go with minkowski.
    @staticmethod
    def _convex_parts(
        section: _m.CrossSection,
    ) -> list[list[tuple[float, float]]]:
        parts: list[list[tuple[float, float]]] = []
        for component in section.decompose():
            if (component.hull() - component).is_empty():
                parts.append(
                    [(float(x), float(y)) for x, y in component.to_polygons()[0]]
                )
                continue
            polygons = component.to_polygons()
            vertices = [
                (float(x), float(y)) for polygon in polygons for x, y in polygon
            ]
            for triangle in _m.triangulate(polygons):
                parts.append([vertices[index] for index in triangle])
        return parts

    @staticmethod
    def _sum_sections(
        first: _m.CrossSection, second: _m.CrossSection
    ) -> _m.CrossSection:
        if first.is_empty() or second.is_empty():
            return _m.CrossSection()
        sums = []
        second_parts = Obj2d._convex_parts(second)
        for a in Obj2d._convex_parts(first):
            for b in second_parts:
                points = [(p[0] + q[0], p[1] + q[1]) for p in a for q in b]
                sums.append(_m.CrossSection.hull_points(points))
        return _m.CrossSection.batch_boolean(sums, _m.OpType.Add)

    def minkowski_sum(self: Obj2d, other: Obj2d) -> Obj2d:
        """Return minkowski_sum of this object with other as an Obj2d."""
        if not isinstance(self, Obj2d) or not isinstance(other, Obj2d):
            raise TypeError("minkowski_sum requires two Obj2d operands")
        return Obj2d(Obj2d._sum_sections(self.mo, other.mo), color=self._color)

    def minkowski_difference(self: Obj2d, other: Obj2d) -> Obj2d:
        """Return minkowski_difference of this object with other as an Obj2d.

        An empty other operand would produce the whole plane, which Obj2d cannot
        represent; it raises ValueError instead.
        """
        if not isinstance(other, Obj2d):
            raise TypeError("minkowski_difference requires two Obj2d operands")
        if other.is_empty():
            raise ValueError(
                "minkowski_difference with an empty other operand is unbounded"
            )
        if self.is_empty():
            return Obj2d(color=self._color)

        ax0, ay0, ax1, ay1 = self.bounding_box()
        bx0, by0, bx1, by1 = other.bounding_box()
        x0, y0, x1, y1 = ax0 - bx0, ay0 - by0, ax1 - bx1, ay1 - by1
        if x1 <= x0 or y1 <= y0:
            return Obj2d(color=self._color)

        bounds = _m.CrossSection.square((ax1 - ax0, ay1 - ay0)).translate((ax0, ay0))
        candidates = _m.CrossSection.square((x1 - x0, y1 - y0)).translate((x0, y0))
        forbidden = Obj2d._sum_sections(bounds - self.mo, other.mo.scale((-1, -1)))
        return Obj2d(candidates - forbidden, color=self._color)

    def mirror(self, axes: tuple[bool, bool]) -> Obj2d:
        """
        Mirror this object around the given axes.

        To understand this, pretend you are holding you right hand up in front of a mirror.
        Consider the hand in mirror the original image, but flattened to 2D.
        Mirror over the x axis and you will get an image to the left that looks like a left hand.
        Mirror over the y axis and you will get an image of the right hand upside down.
        Mirror over the x and y axes and you will get an image a left hand upside down.

        From a mathematical standpoint, mirroring negates all points on each selected axis.

        """
        uv = [0, 0]
        if axes[0]:
            uv[0] = 1
        if axes[1]:
            uv[1] = 1
        return Obj2d(self.mo.mirror(uv), self._color)

    def num_verts(self) -> int:
        """
        The number of vertices in this object.

        This is useful in unit testing shapes.

        It is very difficult to check that a shape is correct, but knowing that a correct
        number of vertices is present goes a long way to making sure things are healthy.
        """
        return self.mo.num_vert()

    def offset(
        self, delta: float, join_type: str, miter_limit: float = 2.0, segments: int = -1
    ) -> Obj2d:
        """
        Offset (or inset) a 2D object by a given distance called `delta`.
        A negative delta will cause an inset to be done.

        Select `join_type` from `"square"`, `"round"`, or `"miter"`.
        To understand `miter_limit`, see: [Clipper2 MiterLimit](https://www.angusj.com/clipper2/Docs/Units/Clipper.Offset/Classes/ClipperOffset/Properties/MiterLimit.htm)

        For `segments` see the documentation of [`Config.set_default_segments`](index.html#piecad.Config.set_default_segments).

        """
        if segments == -1:
            segments = Config.get_default_segments()
        _chkGE("segments", segments, 3)

        if join_type == "round":
            jt = _m.JoinType.Round
        elif join_type == "square":
            jt = _m.JoinType.Square
        elif join_type == "miter":
            jt = _m.JoinType.Miter
        else:
            raise ValidationError(
                'Invalid join type specified, must be one of: "round", "square", or "miter"'
            )
        o2 = Obj2d(self.mo.offset(delta, jt, miter_limit, segments))
        o2._color = self._color
        return o2

    def piecut(
        self, start_angle=0, end_angle=90, both=False
    ) -> Obj2d | tuple[Obj2d, Obj2d]:
        """
        Cut a wedge out of this object.

        It returns a copy of this object minus the wedge.

        Or if `both` is `True` it returns a tuple of the object minus the wedge and the object intersected with the wedge.
        """
        if end_angle < start_angle:
            end_angle = end_angle + 360.0
        x1, y1, x2, y2 = self.bounding_box()
        c_x = (x2 + x1) / 2.0
        c_y = (y2 + y1) / 2.0
        rad = max(x2 - x1, y2 - y1) * 4
        pts = []
        if end_angle - start_angle != 180.0:
            pts.append((c_x, c_y))
        pts.append((rad * cos(start_angle) + c_x, rad * sin(start_angle) + c_y))
        ang = 90 + start_angle
        while ang < end_angle:
            pts.append((rad * cos(ang) + c_x, rad * sin(ang) + c_y))
            ang = ang + 90
        pts.append((rad * cos(end_angle) + c_x, rad * sin(end_angle) + c_y))
        cutter = Obj2d(_m.CrossSection([pts]))
        o1 = difference(self, cutter)
        o1._color = self._color
        if both:
            o2 = intersect(self, cutter)
            o2._color = self._color
            return (o1, o2)
        return o1

    def resize(self, sizes: list[tuple[float | None, float | None]]) -> Obj2d:
        """
        Resize this object to a specific size on each axis.

        If an axis size is specified as zero, it is automatically calculated by the other specified size to
        maintain the same size ratio between the two sizes.

        If an axis size is specified as `None`, no change is made to that axis.
        """
        _chkV2("sizes", sizes)
        if (sizes[0] == None or sizes[0] == 0) and (sizes[1] == None or sizes[1] == 0):
            return self.scale((1, 1))

        min_x, min_y, max_x, max_y = self.bounding_box()
        self_sizes = [max_x - min_x, max_y - min_y]

        sf = [1, 1]
        for i in range(len(sizes)):
            if sizes[i] == None:
                continue
            if sizes[i] == 0:
                continue
            sf[i] = sizes[i] / self_sizes[i]
            if sizes[(i + 1) % 2] == 0:
                sf[(i + 1) % 2] = sf[i]
        return self.scale(sf)

    def revolve(self, revolve_degrees: float = 360.0, segments: int = -1) -> Obj3d:
        """
        Create an Obj3d by revolving this object around the Y-axis, then rotating it so that Y becomes Z.

        For `segments` see the documentation of [`Config.set_default_segments`](index.html#piecad.Config.set_default_segments).
        """
        o3 = revolve(self, revolve_degrees, segments)
        return o3

    def rotate(self, degrees: float) -> Obj2d:
        """
        Rotate this object by the given degrees.

        """
        return Obj2d(self.mo.rotate(degrees), color=self._color)

    def scale(self, factors: list[float, float]) -> Obj2d:
        """
        Scale this object by the given factors.

        If you want no change, use `1.0`, that means 100% (thus unchanged).
        """
        _chkV2("factors", factors)
        return Obj2d(self.mo.scale(factors), color=self._color)

    def simplify(self, tolerance: float = 0) -> Obj2d:
        """
        Return a simplified version of this object.

        Using a tolerance of 0 means that the current tolerance will be used.
        """
        _chkGE("tolerance", tolerance, 0)
        return Obj2d(self.mo.simplify(tolerance))

    def to_paths(self) -> list[list[float, float]]:
        """
        Return a list of paths, each of which is a list of vertices that make up this object.
        """
        import struct

        paths = self.mo.to_polygons()
        pls = []
        for p in paths:
            pl = list(struct.iter_unpack("=dd", p))
            pls.append(pl)
        return pls

    def transform(
        self, matrix2x3: tuple[tuple[float, float, float], tuple[float, float, float]]
    ) -> Obj2d:
        """
        Transform this object with the given affine transformation matrix.

        If you don't know what this is, you probably don't need it.
        """
        if len(matrix2x3) != 2 or len(matrix2x3[0]) != 3 or len(matrix2x3[1]) != 3:
            raise ValueError("Improperly sized 2x3 matrix.")

        return Obj2d(self.mo.transform(matrix2x3), color=self._color)

    def translate(self, offsets: list[float, float]) -> Obj2d:
        """
        Translate (move) this object by the given offsets.
        """
        _chkV2("offsets", offsets)
        return Obj2d(self.mo.translate(offsets), color=self._color)


class Config:
    """
    User changeable global settings.

    You can use these in your script and you can also create a file called `.piecadrc`
    in your home directory to set these values every time you run a Piecad script.
    Your `.piecadrc` can only contain `Config` calls and `print` statements.

    Example `.piecadrc`:

    ```
    Config.set_default_color("tan")
    print("Changed default color:", Config.get_default_color())
    ```
    """

    def __init__(self):
        pass

    _default_segments = 36
    _default_min_angle = 12.0
    _default_min_edge_length = 2.0
    _default_units = "mm"
    _layer_resolution = 0.1
    _default_color = _parse_color("tan")

    # Prevent instantiation
    # def __new__(cls, *args, **kwargs):
    # raise TypeError(f"{cls.__name__} cannot be instantiated.")

    @classmethod
    def get_default_segments(cls) -> int:
        """
        Get the default number of segments used by circular objects.
        """
        return cls._default_segments

    @classmethod
    def set_default_segments(cls, segments: int = 36) -> None:
        """
        Set the default number of segments used by circular objects.

        Functions that produce circular objects need to know how
        many segments should be used to draw the "circle".
        For example if you call the `circle` function with `segments = 4`
        it will produce a square... in most cases undesirable, though
        a `circle` with `segments = 6` will produce a hexagon which
        can be useful.
        In most cases a higher number is desired as it produces objects
        that look truly round.

        The default value of `segments` is 36.

        If you need a circular objects primary axes to have exact values (at the
        90 degree marks), choose a `segments` value that is a multiple of 4.

        In circular functions, if the value passed in for `segments` is `-1`, then
        the `default_segments` value is used. Thus circular functions have
        a default value for `segments` of `-1`.

        A more advanced way to control the number of segments is to use:
        [`Config.calc_segs`](index.html#piecad.Config.calc_segs).
        You must call this function directly for each circular object you want to
        calculate the default segments for.
        """
        _chkGE("segments", segments, 3)
        cls._default_segments = segments

    @classmethod
    def get_default_min_angle(cls) -> float:
        """
        Get the default minimum angle used by circular objects.

        Used by [`Config.calc_segs`](index.html#piecad.Config.calc_segs).
        """
        return cls._default_min_angle

    @classmethod
    def set_default_min_angle(cls, angle: float = 12.0) -> None:
        """
        Set the default minimum angle used by circular objects.

        Used by [`Config.calc_segs`](index.html#piecad.Config.calc_segs).
        """
        _chkGT("angle", angle, 0.0)
        cls._default_min_angle = angle

    @classmethod
    def get_default_min_edge_length(cls) -> float:
        """
        Get the default minimum edge length used by circular objects.

        Used by [`Config.calc_segs`](index.html#piecad.Config.calc_segs).
        """
        return cls._default_min_edge_length

    @classmethod
    def set_default_min_edge_length(cls, length: float = 2.0) -> None:
        """
        Set the default minimum edge length used by circular objects.

        Used by [`Config.calc_segs`](index.html#piecad.Config.calc_segs).
        """
        _chkGT("length", length, 0)
        cls._default_min_edge_length = length

    @classmethod
    def calc_segs(cls, radius: float, min_a: float = None, min_el: float = None) -> int:
        """
        Calculate default segments based on minimum angle (min_a)
        and minimum edge length (min_el).
        If a parameter is None, then the global default value is used.

        This is never automatically called; you must call it directly for each circular object
        you want to calculate the default segments for.
        """
        if min_a is None:
            min_a = cls._default_min_angle
        if min_el is None:
            min_el = cls._default_min_edge_length
        _chkGT("min_a", min_a, 0.0)
        _chkGT("min_el", min_el, 0.0)

        num_seg_angle = 360.0 / min_a
        num_seg_edge_length = 2.0 * abs(radius) * math.pi / min_el
        n_seg = int(min(num_seg_angle, num_seg_edge_length))
        r = n_seg % 4
        if r != 0:
            n_seg += 4 - r
        return max(n_seg, 4)

    @classmethod
    def get_default_units(cls) -> str:
        """
        Get the default units used by this script.
        This defaults to "mm" for millimeters.
        It may also be "cm" for centimeters or "in" for inches.
        """
        return cls._default_units

    @classmethod
    def set_default_units(cls, units: str = "mm") -> None:
        """
        Set the default units used in this script.
        Most 3D printing uses "mm" for millimeters.
        But it can also be "cm" for centimeters or "in" for inches.
        """
        _chkIn("units", units, ["mm", "cm", "in"])
        cls._default_units = units

    @classmethod
    def get_layer_resolution(cls) -> float:
        """
        Get the layer resolution used in printing in this script.
        If you have more than one resolution, use the smallest.
        For most 3D printing, the default of 0.1 is sufficient.
        """
        return cls._layer_resolution

    @classmethod
    def set_layer_resolution(cls, resolution: float) -> None:
        """
        Set the layer resolution used in printing in this script.
        If you have more than one resolution, use the smallest.
        For most 3D printing, the default of 0.1 is sufficient.
        """
        _chkGT("resolution", resolution, 0)
        cls._layer_resolution = resolution

    @classmethod
    def get_default_color(cls) -> tuple[int, int, int]:
        """
        Returns the RGB values for the current default color.
        """
        return cls._default_color

    @classmethod
    def set_default_color(cls, cspec: tuple[int, int, int] | str) -> None:
        """
        Assign the given color for use as a default color for objects.</summary>
            The `cspec` parameter has 3 formats:

            *   A tuple of RGB color values, where each value is between
                0 and 255. Such as: `(255, 128, 0)`

            * A string beginning with "#" followed by 6 hex digits
                representing RGB. Such as "#FF00FF"
            * A string that is one of the basic or extended CSS color names.
              For a list of color names see: [Color keywords](https://www.w3.org/wiki/CSS/Properties/color    /keywords)
        """
        cls._default_color = _parse_color(cspec)


def _chkIn(name: str, val: object, const: list) -> bool:
    if val not in const:
        raise ValidationError(f"Parameter {name} must be equal to a value in {const}")


def _chkGE(name: str, val: object, const: object) -> bool:
    if val < const:
        raise ValidationError(
            f"Parameter {name} must be greater than or equal to {const}"
        )


def _chkGT(name: str, val: object, const: object) -> bool:
    if val <= const:
        raise ValidationError(f"Parameter {name} must be greater than {const}")


def _chkTY(name: str, v1: object, v2: object) -> bool:
    if type(v1) != v2:
        raise ValidationError(f"Parameter {name} must be of type {v1}")


def _chkNum(name: str, v1: object) -> bool:
    if type(v1) != float and type(v1) != int:
        raise ValidationError(f"Parameter {name} must be of type float or int")


def _chkV2(name: str, v1: object) -> bool:
    if type(v1) != list and type(v1) != tuple:
        raise ValidationError(f"Parameter {name} must be of type list or tuple")
    if len(v1) != 2:
        raise ValidationError(f"Parameter {name} list/tuple must have length of 2.")


def _chkV3(name: str, v1: object) -> bool:
    if type(v1) != list and type(v1) != tuple:
        raise ValidationError(f"Parameter {name} must be of type list or tuple")
    if len(v1) != 3:
        raise ValidationError(f"Parameter {name} list/tuple must have length of 3.")


def _chkGO(name: str, v1: object) -> bool:
    ty = type(v1)
    if ty != Obj3d and ty != Obj2d:
        raise ValidationError(f"Parameter {name} must be of type, Obj2d or Obj3d")


def _chkGOTY(name: str, ty: object) -> bool:
    if ty != Obj3d and ty != Obj2d:
        raise ValidationError(f"Parameter {name} must be of type, Obj2d or Obj3d")


def _handle_piecadrc():
    import os
    from pathlib import Path as _Path

    fname = str(_Path(_Path.home() / ".piecadrc"))
    if os.path.exists(fname):
        with open(fname, "r") as f:
            s = "".join(f.readlines())
        exec(s, {"Config": Config, "print": print})


_const = _namedtuple("_const", ["epsilon", "sqrt_2"])
Const = _const(epsilon=1e-12, sqrt_2=2**0.5)
"""
`Const` a namedtuple holding global constants for the Piecad library.

Const.epsilon - The default epsilon value for precision comparisons.
<br>
Const.sqrt_2 - The square root of 2.
"""

from .utilities import *
from .bulk_ops import *
from .trigonometry import *
from .primitives_2d import *
from .primitives_3d import *

_handle_piecadrc()
del trigonometry
del utilities
del bulk_ops
del primitives_2d
del primitives_3d
del lin_math
