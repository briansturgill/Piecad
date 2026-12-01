import math
import pytest

from piecad import (
    Config,
    Obj3d,
    ValidationError,
    cone,
    cuboid,
    cylinder,
    difference,
    polygon,
    quick_check_mesh,
    union,
)
from piecad._edge_modification import (
    bevel_2d,
    bevel_3d,
    bezier_2d,
    bezier_3d,
    classify_edges,
    comma_2d,
    comma_3d,
    elliptic_2d,
    elliptic_3d,
    face_normal,
    fillet_2d,
    fillet_3d,
    sawtooth_2d,
    sawtooth_3d,
    triple_bevel_2d,
    triple_bevel_3d,
)


def test_face_normal_uses_newell_method():
    vertices = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]

    assert face_normal(vertices, (0, 1, 2)) == (0.0, 0.0, 1.0)


def test_face_normal_rejects_degenerate_face():
    vertices = [(0, 0, 0), (1, 0, 0), (2, 0, 0)]

    with pytest.raises(ValueError, match="Degenerate face has no normal"):
        face_normal(vertices, (0, 1, 2))


def test_classify_edges_finds_concave_shared_edge():
    vertices = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    faces = [(0, 1, 2), (1, 0, 3)]

    inner_edges, outer_edges = classify_edges(vertices, faces)

    assert len(inner_edges) == 1
    assert outer_edges == []


def test_classify_edges_entries_carry_edge_length_and_normals():
    # Each outer/inner edge entry must expose edge_length, signed_angle,
    # and both adjacent face normals (used by modify_edges's
    # min_edge_length / angle_range / include / exclude filters).
    block = cuboid([10.0, 10.0, 10.0])
    vertices, faces = block.to_verts_and_faces()

    inner_edges, outer_edges = classify_edges(vertices, faces)

    assert inner_edges == []
    assert len(outer_edges) == 12

    for edge, edge_length, signed_angle, first_normal, second_normal in outer_edges:
        assert len(edge) == 2
        assert edge_length == pytest.approx(10.0)
        assert abs(signed_angle) == pytest.approx(90.0)
        assert len(first_normal) == 3
        assert len(second_normal) == 3


@pytest.mark.parametrize("mod_type", ["fillet", "chamfer"])
def test_modify_edges_min_edge_length_filters_short_edges(mod_type):
    block = cuboid([10.0, 10.0, 10.0])

    unfiltered = block.modify_edges(
        mod_type=mod_type,
        size=0.5,
        min_edge_length=2.0,
        angle_range=(80, 100),
        include=None,
        exclude=None,
    )
    filtered = block.modify_edges(
        mod_type=mod_type,
        size=0.5,
        min_edge_length=20.0,
        angle_range=(80, 100),
        include=None,
        exclude=None,
    )

    assert unfiltered.volume() < block.volume()
    assert filtered.volume() == pytest.approx(block.volume())


@pytest.mark.parametrize("mod_type", ["fillet", "chamfer"])
def test_modify_edges_angle_range_filters_by_dihedral_angle(mod_type):
    block = cuboid([10.0, 10.0, 10.0])

    in_range = block.modify_edges(
        mod_type=mod_type,
        size=0.5,
        min_edge_length=2.0,
        angle_range=(80, 100),
        include=None,
        exclude=None,
    )
    out_of_range = block.modify_edges(
        mod_type=mod_type,
        size=0.5,
        min_edge_length=2.0,
        angle_range=(0, 10),
        include=None,
        exclude=None,
    )

    assert in_range.volume() < block.volume()
    assert out_of_range.volume() == pytest.approx(block.volume())


@pytest.mark.parametrize("mod_type", ["fillet", "chamfer"])
def test_modify_edges_include_and_exclude_use_endpoint_bounding_boxes(mod_type):
    block = cuboid([10.0, 10.0, 10.0])
    one_vertical_edge = [(-0.1, -0.1, -0.1, 0.1, 0.1, 10.1)]

    only_included = block.modify_edges(
        mod_type=mod_type,
        size=0.5,
        min_edge_length=2.0,
        angle_range=(80, 100),
        include=one_vertical_edge,
        exclude=None,
    )
    excluded_same_edge = block.modify_edges(
        mod_type=mod_type,
        size=0.5,
        min_edge_length=2.0,
        angle_range=(80, 100),
        include=one_vertical_edge,
        exclude=one_vertical_edge,
    )
    full = block.modify_edges(
        mod_type=mod_type,
        size=0.5,
        min_edge_length=2.0,
        angle_range=(80, 100),
        include=None,
        exclude=None,
    )

    # include alone removes material only for the one selected edge.
    assert only_included.volume() < block.volume()
    assert only_included.volume() > full.volume()
    # exclude always wins when the same edge appears in both lists.
    assert excluded_same_edge.volume() == pytest.approx(block.volume())


@pytest.mark.parametrize("reverse", [False, True])
def test_modify_edge_selects_one_edge_in_either_endpoint_order(reverse):
    block = cuboid((10, 10, 10))
    edge = ((0, 0, 0), (0, 0, 10))
    if reverse:
        edge = edge[::-1]
    result = block.modify_edge(edge, "fillet", size=0.5)
    expected = block.modify_edges(
        "fillet", size=0.5, include=[(-0.1, -0.1, -0.1, 0.1, 0.1, 10.1)]
    )

    assert 0 < result.volume() < block.volume()
    assert difference(expected, result).volume() == pytest.approx(0, abs=1e-8)
    assert difference(result, expected).volume() == pytest.approx(0, abs=1e-8)


@pytest.mark.parametrize(
    ("profile_2d", "cutter_3d"),
    [
        (bevel_2d, bevel_3d),
        (bezier_2d, bezier_3d),
        (comma_2d, comma_3d),
        (elliptic_2d, elliptic_3d),
        (fillet_2d, fillet_3d),
        (triple_bevel_2d, triple_bevel_3d),
    ],
)
def test_2d_profile_matches_straight_cutter_cross_section(profile_2d, cutter_3d):
    edge = ((-2, 0, 0), (2, 0, 0), (0, -1, 0), (0, 0, -1))
    profile = profile_2d(size=1)
    cutter = cutter_3d(edge, size=1)

    assert profile.area() > 0
    assert cutter.volume() == pytest.approx(4 * profile.area(), rel=1e-6)


def test_elliptic_cutter_removes_material_outside_the_ellipse():
    size = 2
    width = size * (2 - math.sqrt(2))
    cutter = elliptic_2d(size=size, overhang=0, segments=512)

    assert cutter.area() == pytest.approx(width * size * (1 - math.pi / 4), rel=1e-3)


def test_sawtooth_profile_is_a_section_of_the_varying_cutter():
    edge = ((-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 0, -1))
    cutter = sawtooth_3d(edge, size=1).transform(
        ((0, 1, 0, 0), (0, 0, 1, 0), (1, 0, 0, 0))
    )
    center = cutter.slice(0)
    other_section = cutter.slice(0.5)
    profile = sawtooth_2d(size=1)

    assert difference(profile, center).area() == pytest.approx(0, abs=1e-8)
    assert difference(center, profile).area() == pytest.approx(0, abs=1e-8)
    assert abs(center.area() - other_section.area()) > 1e-3


@pytest.mark.parametrize(
    "mod_type",
    [
        "bevel",
        "bezier",
        "chamfer",
        "comma",
        "elliptic",
        "fillet",
        "sawtooth",
        "triple_bevel",
    ],
)
@pytest.mark.parametrize(
    ("height", "outward"), [(0, True), (10, True), (0, False), (10, False)]
)
def test_modify_circular_edges_cuts_selected_rim(mod_type, height, outward):
    block = cylinder(10, 10)
    if not outward:
        block = difference(block, cylinder(10, 5))
    radius = 10 if outward else 5

    result = block.modify_circular_edges(
        mod_type, (0, 0, height), radius, outward, size=1
    )
    removed = difference(block, result)

    assert 0 < result.volume() < block.volume()
    near_rim = 0.25 if height == 0 else 9.75
    away_from_rim = 9.75 if height == 0 else 0.25
    assert removed.slice(near_rim).area() > 0.1
    assert removed.slice(away_from_rim).area() == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize("outward", [True, False])
def test_modify_elliptical_edges_matches_scaled_circular_cutter(outward):
    circle = cylinder(10, 8)
    if not outward:
        circle = difference(circle, cylinder(10, 4))
    radius = 8 if outward else 4
    ellipse = circle.scale((1, 1.5, 1)).translate((4, -3, 2))
    expected = (
        circle.modify_circular_edges("chamfer", (0, 0, 10), radius, outward, size=1)
        .scale((1, 1.5, 1))
        .translate((4, -3, 2))
    )

    result = ellipse.modify_circular_edges(
        "chamfer", (4, -3, 12), (radius, radius * 1.5), outward, size=1
    )

    assert difference(expected, result).volume() == pytest.approx(0, abs=1e-7)
    assert difference(result, expected).volume() == pytest.approx(0, abs=1e-7)


@pytest.mark.parametrize("outward", [True, False])
def test_circular_cutter_matches_rotated_rim_segments(outward):
    block = cylinder(10, 10, segments=7)
    if not outward:
        block = difference(block, cylinder(10, 5, segments=7))
    block = block.rotate((0, 0, 13))
    radius = 10 if outward else 5

    result = block.modify_circular_edges("chamfer", (0, 0, 10), radius, outward, size=1)
    expected = cylinder(10, 9.5 if outward else 10, segments=7)
    if not outward:
        expected = difference(expected, cylinder(10, 5.5, segments=7))
    expected_slice = expected.rotate((0, 0, 13)).slice(9.5)
    actual_slice = result.slice(9.5)

    assert difference(expected_slice, actual_slice).area() == pytest.approx(0, abs=1e-5)
    assert difference(actual_slice, expected_slice).area() == pytest.approx(0, abs=1e-5)


@pytest.mark.parametrize(
    ("origin", "radius", "outward"),
    [((0, 0, 5), 10, True), ((0, 0, 10), 8, True), ((0, 0, 10), 10, False)],
)
def test_modify_circular_edges_rejects_unmatched_rim(origin, radius, outward):
    with pytest.raises(ValueError, match="could not uniquely identify"):
        cylinder(10, 10).modify_circular_edges(
            "fillet", origin, radius, outward, size=1
        )


@pytest.mark.parametrize("radius", [0, -1, float("inf"), (1, 0), (1, 2, 3)])
def test_modify_circular_edges_rejects_invalid_radius(radius):
    with pytest.raises(ValueError, match="radius"):
        cylinder(10, 10).modify_circular_edges("fillet", (0, 0, 10), radius, size=1)


def test_modify_circular_edges_rejects_invalid_geometry_and_type():
    block = cylinder(10, 10)
    with pytest.raises(ValueError, match="origin"):
        block.modify_circular_edges("fillet", (0, float("nan"), 10), 10, size=1)
    with pytest.raises(ValueError, match="outer radius"):
        block.modify_circular_edges("fillet", (0, 0, 10), 1, size=1)
    with pytest.raises(ValueError, match="could not uniquely identify"):
        Obj3d().modify_circular_edges("fillet", (0, 0, 10), 10, size=1)
    with pytest.raises(ValueError, match="could not uniquely identify"):
        cone(10, 10, 5).modify_circular_edges("fillet", (0, 0, 10), 5, size=1)
    with pytest.raises(ValidationError, match="mod_type"):
        block.modify_circular_edges("invalid", (0, 0, 10), 10, size=1)


def test_modify_circular_edges_rejects_irregular_segments():
    points = [
        (10 * math.cos(angle), 10 * math.sin(angle))
        for angle in (0, math.pi / 4, math.pi, 3 * math.pi / 2)
    ]
    block = polygon([points]).extrude(10)

    with pytest.raises(ValueError, match="regularly segmented"):
        block.modify_circular_edges("fillet", (0, 0, 10), 10, size=1)


@pytest.mark.parametrize("mod_type", ["comma", "sawtooth", "triple_bevel"])
def test_modify_edges_supports_printable_profiles(mod_type):
    block = cuboid((10, 10, 10))
    result = block.modify_edges(
        mod_type, size=0.5, include=[(-0.1, -0.1, -0.1, 10.1, 0.1, 0.1)]
    )

    assert 0 < result.volume() < block.volume()


def test_geodesic_decorator_builds_valid_faceted_cube_and_normalizes_segments():
    block = cuboid((10, 10, 10))
    geodesic = block.modify_edges("fillet", size=1, decorator="geodesic", segments=3)
    geodesic_64 = block.modify_edges(
        "fillet", size=1, decorator="geodesic", segments=64
    )
    spherical = block.modify_edges("fillet", size=1, decorator="spherical", segments=64)
    vertices, faces = geodesic.to_verts_and_faces()

    assert 0 < geodesic.volume() < block.volume()
    assert geodesic.volume() == pytest.approx(geodesic_64.volume(), abs=1e-9)
    assert abs(geodesic.volume() - spherical.volume()) > 1e-3
    assert quick_check_mesh(vertices, faces) == ""


def test_geodesic_decorator_rejects_non_fillet_side_profiles():
    with pytest.raises(ValidationError, match="geodesic require fillet sides"):
        cuboid((10, 10, 10)).modify_edges("bevel", size=1, decorator="geodesic")


def test_spherical_fillet_seam_simplification_preserves_face_colors():
    from piecad.utilities import _face_colors

    block = union(
        cuboid((20, 16, 9)).color("red"),
        cuboid((20, 16, 9)).translate((0, 0, 9)).color("blue"),
    )
    result = block.modify_edges(
        ("fillet", "fillet", "elliptic"),
        size=3,
        segments=100,
        decorator="spherical",
    )
    mesh = result.mo.to_mesh64()
    colors = _face_colors(mesh)
    assert {(255, 0, 0), (0, 0, 255)} <= {tuple(color) for color in colors}
    for face, color in zip(mesh.tri_verts, colors):
        heights = mesh.vert_properties[face, 2]
        if tuple(color) == (255, 0, 0):
            assert max(heights) <= 9
        elif tuple(color) == (0, 0, 255):
            assert min(heights) >= 9


@pytest.mark.parametrize("profile", ["bezier", "elliptic"])
@pytest.mark.parametrize(
    ("decorator", "corner_func"),
    [
        ("spherical", "_spherical_corner"),
        ("geodesic", "_geodesic_corner"),
    ],
)
def test_profile_decorators_match_the_selected_edge_profile(
    profile, decorator, corner_func, monkeypatch
):
    from piecad._edge_modification import (
        _decorators,
        _geodesic_corner,
        _spherical_corner,
    )

    block = cuboid((10, 10, 10))
    circular_corner = (
        _spherical_corner if corner_func == "_spherical_corner" else _geodesic_corner
    )

    def fillet_corner(corner, edges, **kwargs):
        return circular_corner(
            corner, tuple((edge, "fillet") for edge, _ in edges), **kwargs
        )

    control_name = f"test_{decorator}_fillet_corner"
    monkeypatch.setitem(_decorators, control_name, fillet_corner)
    profiled = block.modify_edges(
        (profile, "fillet", profile),
        size=1,
        decorator=decorator,
        segments=64,
    )
    circular = block.modify_edges(
        (profile, "fillet", profile),
        size=1,
        decorator=control_name,
        segments=64,
    )
    vertices, faces = profiled.to_verts_and_faces()

    assert 0 < profiled.volume() < block.volume()
    assert difference(profiled, circular).volume() > 1e-4
    assert difference(circular, profiled).volume() > 1e-4
    assert quick_check_mesh(vertices, faces) == ""


@pytest.mark.parametrize("profile", ["bezier", "comma", "elliptic"])
@pytest.mark.parametrize("decorator", ["spherical", "geodesic"])
def test_decorated_profiles_join_edges_with_both_top_flips(profile, decorator):
    block = cuboid((10, 10, 10))
    results = [
        block.modify_edges(
            (profile, "fillet", profile),
            size=1,
            segments=64,
            decorator=decorator,
            flip_on_top=flip,
        )
        for flip in (True, False)
    ]
    for result in results:
        vertices, faces = result.to_verts_and_faces()
        assert quick_check_mesh(vertices, faces) == ""
        cross_section = result.transform(((0, 1, 0, 0), (0, 0, 1, 0), (1, 0, 0, 0)))
        corner_side = cross_section.slice(1 - 1e-5)
        edge_side = cross_section.slice(1 + 1e-5)
        # Allow for the faceted geodesic patch at the unit-size corner seam.
        assert (
            difference(corner_side, edge_side).area()
            + difference(edge_side, corner_side).area()
        ) < 5e-3

    flipped_top, unflipped_top = [result.slice(9.5) for result in results]
    flipped_bottom, unflipped_bottom = [result.slice(0.5) for result in results]
    assert (
        difference(flipped_top, unflipped_top).area()
        + difference(unflipped_top, flipped_top).area()
    ) > 1e-3
    assert difference(flipped_bottom, unflipped_bottom).area() == pytest.approx(
        0, abs=1e-8
    )
    assert difference(unflipped_bottom, flipped_bottom).area() == pytest.approx(
        0, abs=1e-8
    )


@pytest.mark.parametrize(
    ("shorthand", "expanded"),
    [
        ("fillet", ("fillet", "fillet", "elliptic")),
        ("bezier", ("bezier", "fillet", "bezier")),
        ("bevel", ("bevel", "bevel", "bevel")),
        ("chamfer", ("chamfer", "chamfer", "chamfer")),
        ("comma", ("comma", "fillet", "comma")),
        ("elliptic", ("elliptic", "fillet", "elliptic")),
        ("triple_bevel", ("triple_bevel", "fillet", "triple_bevel")),
        ("sawtooth", ("sawtooth", "fillet", "sawtooth")),
    ],
)
def test_modify_edges_shorthand_expands_to_top_side_bottom_tuple(shorthand, expanded):
    block = cuboid((10, 10, 10))

    short = block.modify_edges(shorthand, size=0.5)
    explicit = block.modify_edges(expanded, size=0.5)

    assert 0 < short.volume() < block.volume()
    assert difference(short, explicit).volume() == pytest.approx(0, abs=1e-8)
    assert difference(explicit, short).volume() == pytest.approx(0, abs=1e-8)


@pytest.mark.parametrize(
    ("bounds", "profile"),
    [
        ((-0.1, -0.1, 9.9, 10.1, 10.1, 10.1), "bevel"),  # top edges
        ((-0.1, -0.1, -0.1, 0.1, 0.1, 10.1), "fillet"),  # one vertical edge
        ((-0.1, -0.1, -0.1, 10.1, 10.1, 0.1), "comma"),  # bottom edges
    ],
)
def test_modify_edges_tuple_selects_profile_by_edge_position(bounds, profile):
    block = cuboid((10, 10, 10))

    mixed = block.modify_edges(("bevel", "fillet", "comma"), size=0.5, include=[bounds])
    expected = block.modify_edges((profile,) * 3, size=0.5, include=[bounds])

    assert 0 < mixed.volume() < block.volume()
    assert difference(mixed, expected).volume() == pytest.approx(0, abs=1e-8)
    assert difference(expected, mixed).volume() == pytest.approx(0, abs=1e-8)


@pytest.mark.parametrize(
    "mod_type",
    ["bezier", "comma", "elliptic", "sawtooth", "triple_bevel"],
)
def test_modify_edges_side_profile_controls_vertical_edges(mod_type):
    block = cuboid((10, 10, 10))
    one_vertical_edge = [(-0.1, -0.1, -0.1, 0.1, 0.1, 10.1)]

    filleted = block.modify_edges(("fillet",) * 3, size=0.5, include=one_vertical_edge)
    result = block.modify_edges((mod_type,) * 3, size=0.5, include=one_vertical_edge)

    # Vertical edges must use the requested side profile, not fall back to a fillet.
    assert 0 < result.volume() < block.volume()
    assert abs(result.volume() - filleted.volume()) > 1e-6


def test_modify_edges_rejects_invalid_tuples():
    block = cuboid((10, 10, 10))

    with pytest.raises(ValidationError, match="mod_type"):
        block.modify_edges(("fillet", "invalid", "fillet"), size=0.5)
    with pytest.raises(ValidationError, match="top, side, bottom"):
        block.modify_edges(("fillet", "fillet"), size=0.5)


@pytest.mark.parametrize(
    "mod_type",
    ["bezier", "comma", "elliptic", "sawtooth", "triple_bevel"],
)
def test_modify_edges_flip_on_top_only_affects_top_edges(mod_type):
    block = cuboid((10, 10, 10))
    top = [(-0.1, -0.1, 9.9, 10.1, 10.1, 10.1)]
    bottom = [(-0.1, -0.1, -0.1, 10.1, 10.1, 0.1)]

    flipped = block.modify_edges(
        (mod_type,) * 3, size=0.5, include=top, flip_on_top=True
    )
    unflipped = block.modify_edges(
        (mod_type,) * 3, size=0.5, include=top, flip_on_top=False
    )
    assert difference(flipped, unflipped).volume() > 1e-6

    flipped_bottom = block.modify_edges(
        (mod_type,) * 3, size=0.5, include=bottom, flip_on_top=True
    )
    unflipped_bottom = block.modify_edges(
        (mod_type,) * 3, size=0.5, include=bottom, flip_on_top=False
    )
    assert difference(flipped_bottom, unflipped_bottom).volume() == pytest.approx(
        0, abs=1e-8
    )


def test_modify_edge_honors_flip_on_top():
    block = cuboid((10, 10, 10))
    top_edge = ((0, 0, 10), (10, 0, 10))

    flipped = block.modify_edge(top_edge, "comma", size=0.5, flip_on_top=True)
    unflipped = block.modify_edge(top_edge, "comma", size=0.5, flip_on_top=False)

    assert difference(flipped, unflipped).volume() > 1e-6


@pytest.mark.parametrize(
    ("mod_type", "default_flip"),
    [
        ("bezier", False),
        ("comma", False),
        ("elliptic", False),
        ("sawtooth", True),
        ("triple_bevel", True),
    ],
)
def test_flip_on_top_default_depends_on_profile(mod_type, default_flip):
    block = cuboid((10, 10, 10))
    top_edge = ((0, 0, 10), (10, 0, 10))
    top = [(-0.1, -0.1, 9.9, 10.1, 0.1, 10.1)]

    default = block.modify_edge(top_edge, mod_type, size=0.5)
    expected = block.modify_edge(top_edge, mod_type, size=0.5, flip_on_top=default_flip)
    opposite = block.modify_edge(
        top_edge, mod_type, size=0.5, flip_on_top=not default_flip
    )
    assert difference(default, expected).volume() == pytest.approx(0, abs=1e-8)
    assert difference(expected, default).volume() == pytest.approx(0, abs=1e-8)
    assert difference(default, opposite).volume() > 1e-6

    mixed = block.modify_edges((mod_type, "fillet", "comma"), size=0.5, include=top)
    assert difference(mixed, expected).volume() == pytest.approx(0, abs=1e-8)
    assert difference(expected, mixed).volume() == pytest.approx(0, abs=1e-8)


@pytest.mark.parametrize("decorator", ["spherical", "geodesic"])
def test_comma_default_flip_reaches_corner_decorators(decorator):
    block = cuboid((10, 10, 10))
    default = block.modify_edges("comma", size=1, decorator=decorator)
    expected = block.modify_edges(
        "comma", size=1, decorator=decorator, flip_on_top=False
    )
    flipped = block.modify_edges("comma", size=1, decorator=decorator, flip_on_top=True)

    assert difference(default, expected).volume() == pytest.approx(0, abs=1e-8)
    assert difference(expected, default).volume() == pytest.approx(0, abs=1e-8)
    assert difference(default, flipped).volume() > 1e-6


def test_custom_corner_decorator_receives_profile_default(monkeypatch):
    from piecad._edge_modification import _decorators

    calls = []

    def decorator(corner, edges, **kwargs):
        calls.append((corner, kwargs["flip_on_top"]))
        return Obj3d(), Obj3d()

    monkeypatch.setitem(_decorators, "test_flip_default", decorator)
    cuboid((10, 10, 10)).modify_edges(
        ("comma", "fillet", "fillet"), size=1, decorator="test_flip_default"
    )

    assert len(calls) == 8
    assert all(flip == (corner[2] == 0) for corner, flip in calls)


def test_overhang_parameter_reaches_all_modify_methods():
    block = cuboid((10, 10, 10))
    can = cylinder(10, 10)
    vertical_edge = ((0, 0, 0), (0, 0, 10))

    # A custom overhang still produces a valid cut; by design it extends the
    # cutter outside the material without changing the removed shape.
    result = block.modify_edges("chamfer", size=0.5, overhang=0.01)
    assert 0 < result.volume() < block.volume()

    # An invalid overhang is rejected by the internal validation, which can
    # only happen if each method forwards the parameter.
    with pytest.raises(ValueError, match="overhang"):
        block.modify_edges("chamfer", size=0.5, overhang=-1)
    with pytest.raises(ValueError, match="overhang"):
        block.modify_edge(vertical_edge, "chamfer", size=0.5, overhang=-1)
    with pytest.raises(ValueError, match="overhang"):
        can.modify_circular_edges("chamfer", (0, 0, 10), 10, size=0.5, overhang=-1)


def test_modify_edges_segments_controls_curved_profiles():
    block = cuboid((10, 10, 10))
    vertical_edge = ((0, 0, 0), (0, 0, 10))

    # A finer fillet cylinder hugs the arc more closely, removing less material.
    coarse = block.modify_edges("fillet", size=1, segments=8)
    fine = block.modify_edges("fillet", size=1, segments=128)
    assert coarse.volume() < fine.volume() < block.volume()

    coarse = block.modify_edge(vertical_edge, "fillet", size=1, segments=8)
    fine = block.modify_edge(vertical_edge, "fillet", size=1, segments=128)
    assert coarse.volume() < fine.volume()


@pytest.mark.parametrize("mod_type", ["comma", "sawtooth"])
def test_modify_edges_segments_reaches_printable_profiles(mod_type):
    block = cuboid((10, 10, 10))

    coarse = block.modify_edges((mod_type,) * 3, size=1, segments=8)
    fine = block.modify_edges((mod_type,) * 3, size=1, segments=128)

    assert difference(fine, coarse).volume() > 1e-9


def test_modify_edges_default_segments_match_config():
    block = cuboid((10, 10, 10))

    default = block.modify_edges("fillet", size=1)
    explicit = block.modify_edges(
        "fillet", size=1, segments=Config.get_default_segments()
    )

    assert difference(default, explicit).volume() == pytest.approx(0, abs=1e-9)
    assert difference(explicit, default).volume() == pytest.approx(0, abs=1e-9)


def test_modify_circular_edges_segments_affects_profile_not_rim():
    can = cylinder(10, 10)

    coarse = can.modify_circular_edges("fillet", (0, 0, 10), 10, size=1, segments=4)
    fine = can.modify_circular_edges("fillet", (0, 0, 10), 10, size=1, segments=128)
    assert coarse.volume() < fine.volume() < can.volume()

    # The cutter's revolution must keep matching the rim's own segmentation.
    seven = cylinder(10, 10, segments=7)
    result = seven.modify_circular_edges("chamfer", (0, 0, 10), 10, size=1, segments=64)
    assert result.slice(9.9).num_verts() == seven.slice(9.9).num_verts()


def test_segments_validated_by_all_modify_methods():
    block = cuboid((10, 10, 10))
    can = cylinder(10, 10)

    with pytest.raises(ValidationError, match="segments"):
        block.modify_edges("fillet", size=1, segments=2)
    with pytest.raises(ValidationError, match="segments"):
        block.modify_edge(((0, 0, 0), (0, 0, 10)), "fillet", size=1, segments=2)
    with pytest.raises(ValidationError, match="segments"):
        can.modify_circular_edges("fillet", (0, 0, 10), 10, size=1, segments=2)
