import math
from pathlib import Path
from runpy import run_path

import pytest
from piecad import (
    ValidationError,
    cuboid,
    cylinder,
    difference,
    load,
    quick_check_mesh,
    register_decorator_for_edge_modification,
    register_profile_for_edge_modification,
    save,
)
from piecad._edge_modification import _decorators, _profiles

EXPERIMENT = run_path(str(Path(__file__).with_name("printable_fillet.py")))
PROFILES = EXPERIMENT["PROFILES"]


@pytest.fixture
def registered_profiles_and_decorator(monkeypatch):
    for name, functions in PROFILES.items():
        monkeypatch.setitem(_profiles, name, (None, None))
        register_profile_for_edge_modification(name, *functions)
    monkeypatch.setitem(_decorators, "profile_corner", None)
    register_decorator_for_edge_modification("profile_corner", EXPERIMENT["profile_corner"])


@pytest.mark.parametrize(
    ("name", "straight_fraction"),
    [
        ("parabola", 0.2426406871),
        ("ellipse_2_1", 0.3044838068),
        ("ellipse_4_1", 0.2601308056),
    ],
)
def test_profile_footprint_straight_length_and_overhang(name, straight_fraction):
    size = 4
    profile = PROFILES[name][1](size=size, overhang=0, segments=128)
    path = [(x + size / 2, z + size / 2) for x, z in profile.to_paths()[0]]
    width = size * (2 - math.sqrt(2))
    assert profile.bounding_box() == pytest.approx(
        (-size / 2, -size / 2, width - size / 2, size / 2), abs=1e-7
    )

    straight = []
    for (x1, z1), (x2, z2) in zip(path, path[1:] + path[:1]):
        if abs(x1) < 1e-7 and abs(x2) < 1e-7:
            continue
        if abs(z1) < 1e-7 and abs(z2) < 1e-7:
            continue
        dx, dz = abs(x2 - x1), abs(z2 - z1)
        assert dx <= dz + 1e-7
        if min(z1, z2) < 1e-7:
            straight.append(math.hypot(dx, dz))

    assert straight == pytest.approx([straight_fraction * size], abs=1e-6)


def test_bezier_has_comma_footprint_and_curves_to_bottom():
    size = 4
    width = size * (2 - math.sqrt(2))
    profile = PROFILES["bezier"][1](size=size, overhang=0, segments=128)
    path = [(x + size / 2, z + size / 2) for x, z in profile.to_paths()[0]]
    assert profile.bounding_box() == pytest.approx(
        (-size / 2, -size / 2, width - size / 2, size / 2), abs=1e-7
    )

    control_x = width - size / 3
    for i in range(17):
        t = i / 16
        expected_x = 3 * (1 - t) * t**2 * control_x + t**3 * width
        expected_z = size * (1 - t)
        assert any(
            abs(x - expected_x) < 1e-6 and abs(z - expected_z) < 1e-6 for x, z in path
        )

    for (x1, z1), (x2, z2) in zip(path, path[1:] + path[:1]):
        if (abs(x1) < 1e-7 and abs(x2) < 1e-7) or (abs(z1) < 1e-7 and abs(z2) < 1e-7):
            continue
        assert abs(x2 - x1) < abs(z2 - z1) + 1e-7


@pytest.mark.parametrize("name", list(PROFILES))
def test_registered_profile_printable_and_3mf_round_trip(name, monkeypatch, tmp_path):
    monkeypatch.setitem(_profiles, name, (None, None))
    register_profile_for_edge_modification(name, *PROFILES[name])
    block = cuboid((24, 20, 12))
    result = block.modify_edges((name, "fillet", name), size=2, segments=64)
    vertices, faces = result.to_verts_and_faces()

    assert 0 < result.volume() < block.volume()
    assert len(result.decompose()) == 1
    assert quick_check_mesh(vertices, faces) == ""
    for face in faces:
        a, b, c = (vertices[i] for i in face)
        u = [b[i] - a[i] for i in range(3)]
        v = [c[i] - a[i] for i in range(3)]
        nx = u[1] * v[2] - u[2] * v[1]
        ny = u[2] * v[0] - u[0] * v[2]
        nz = u[0] * v[1] - u[1] * v[0]
        if nz < -1e-8 and max(a[2], b[2], c[2]) > 1e-7:
            assert math.hypot(nx, ny) >= -nz * (1 - 1e-6)

    filename = tmp_path / f"{name}.3mf"
    save(str(filename), result)
    assert load(str(filename)).volume() == pytest.approx(result.volume(), rel=1e-6)

    can = cylinder(12, 10)
    rim = can.modify_circular_edges(name, (0, 0, 0), 10, size=2)
    assert 0 < rim.volume() < can.volume()
    assert quick_check_mesh(*rim.to_verts_and_faces()) == ""


@pytest.mark.parametrize("name", list(PROFILES))
def test_decorated_corners_match_edges_and_print(
    name, registered_profiles_and_decorator, tmp_path
):
    block = cuboid((24, 20, 12))
    args = ((name, "fillet", name),)
    plain = block.modify_edges(*args, size=2, segments=64)
    result = block.modify_edges(*args, size=2, segments=64, decorator="profile_corner")
    vertices, faces = result.to_verts_and_faces()

    assert 0 < result.volume() < block.volume()
    assert abs(result.volume() - plain.volume()) > 0.1
    assert len(result.decompose()) == 1
    assert quick_check_mesh(vertices, faces) == ""

    for rotation, height in [
        ((0, -90, 0), 2),
        ((0, -90, 0), 22),
        ((90, 0, 0), 2),
        ((90, 0, 0), 18),
        ((0, 0, 0), 2),
        ((0, 0, 0), 10),
    ]:
        decorated_section = result.rotate(rotation).slice(height)
        edge_section = plain.rotate(rotation).slice(height)
        error = difference(decorated_section, edge_section).area()
        error += difference(edge_section, decorated_section).area()
        assert error < 1e-5

    for height in (0.5, 1, 1.5, 10.5, 11, 11.5):
        path = result.slice(height).to_paths()[0]
        inset = min(y for _, y in path)
        expected = 2 - (2 - inset) / math.sqrt(2)
        assert any(
            abs(x - expected) < 1e-5 and abs(y - expected) < 1e-5
            for x, y in path
        )

    for face in faces:
        a, b, c = (vertices[i] for i in face)
        u = [b[i] - a[i] for i in range(3)]
        v = [c[i] - a[i] for i in range(3)]
        nx = u[1] * v[2] - u[2] * v[1]
        ny = u[2] * v[0] - u[0] * v[2]
        nz = u[0] * v[1] - u[1] * v[0]
        if nz < -1e-8 and max(a[2], b[2], c[2]) > 1e-7:
            assert math.hypot(nx, ny) >= -nz * (1 - 1e-6)

    filename = tmp_path / f"decorated_{name}.3mf"
    save(str(filename), result)
    restored = load(str(filename))
    assert restored.volume() == pytest.approx(result.volume(), rel=1e-6)
    assert difference(restored, result).volume() < 1e-4
    assert difference(result, restored).volume() < 1e-4
    assert len(restored.decompose()) == 1
    assert quick_check_mesh(*restored.to_verts_and_faces()) == ""


def test_decorator_bottom_corners_allow_unflipped_top(
    registered_profiles_and_decorator,
):
    block = cuboid((24, 20, 12))
    options = dict(
        size=2,
        segments=64,
        decorator="profile_corner",
        exclude=[(0, 0, 12, 24, 20, 12)],
    )
    flipped = block.modify_edges(("bezier", "fillet", "bezier"), **options)
    unflipped = block.modify_edges(
        ("bezier", "fillet", "bezier"), flip_on_top=False, **options
    )
    assert difference(flipped, unflipped).volume() < 1e-6
    assert difference(unflipped, flipped).volume() < 1e-6


@pytest.mark.parametrize("name", list(PROFILES))
@pytest.mark.parametrize("segments", [64, 128])
def test_unflipped_top_decorator_matches_edges(
    name, segments, registered_profiles_and_decorator, tmp_path
):
    block = cuboid((24, 20, 12))
    args = ((name, "fillet", name),)
    options = dict(size=2, segments=segments, flip_on_top=False)
    plain = block.modify_edges(*args, **options)
    result = block.modify_edges(*args, decorator="profile_corner", **options)

    assert len(result.decompose()) == 1
    assert quick_check_mesh(*result.to_verts_and_faces()) == ""
    for rotation, height in [
        ((0, -90, 0), 2),
        ((0, -90, 0), 22),
        ((90, 0, 0), 2),
        ((90, 0, 0), 18),
        ((0, 0, 0), 2),
        ((0, 0, 0), 10),
    ]:
        for offset in (-1e-5, 1e-5):
            decorated = result.rotate(rotation).slice(height + offset)
            undecorated = plain.rotate(rotation).slice(height + offset)
            error = difference(decorated, undecorated).area()
            error += difference(undecorated, decorated).area()
            assert error < 1e-3

    for height in (10.5, 11, 11.5):
        path = result.slice(height).to_paths()[0]
        inset = min(y for _, y in path)
        expected = 2 - (2 - inset) / math.sqrt(2)
        assert any(
            abs(x - expected) < 1e-5 and abs(y - expected) < 1e-5
            for x, y in path
        )

    filename = tmp_path / f"unflipped_{name}_{segments}.3mf"
    save(str(filename), result)
    restored = load(str(filename))
    assert len(restored.decompose()) == 1
    assert quick_check_mesh(*restored.to_verts_and_faces()) == ""
    assert difference(restored, result).volume() < 1e-4
    assert difference(result, restored).volume() < 1e-4


@pytest.mark.parametrize(
    ("dimensions", "profiles", "options", "message"),
    [
        ((24, 20, 12), ("bezier", "fillet", "bezier"), {"segments": 32}, "segments"),
        ((24, 20, 12), ("bezier", "fillet", "bezier"), {"segments": 66}, "segments"),
        ((3, 20, 12), ("bezier", "fillet", "bezier"), {}, "overlap"),
        ((24, 20, 12), ("bezier", "bevel", "bezier"), {}, "fillet sides"),
    ],
)
def test_decorator_rejects_unsupported_geometry(
    registered_profiles_and_decorator, dimensions, profiles, options, message
):
    options = {"segments": 64, **options}
    with pytest.raises(ValidationError, match=message):
        cuboid(dimensions).modify_edges(
            profiles, size=2, decorator="profile_corner", **options
        )


def test_decorator_rejects_rotated_corners(registered_profiles_and_decorator):
    with pytest.raises(ValidationError, match="axis-aligned"):
        cuboid((24, 20, 12)).rotate((0, 0, 17)).modify_edges(
            ("bezier", "fillet", "bezier"),
            size=2,
            segments=64,
            decorator="profile_corner",
        )
