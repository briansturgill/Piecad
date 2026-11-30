import math
from pathlib import Path
from runpy import run_path

import pytest
from piecad import (
    ValidationError,
    cuboid,
    cylinder,
    difference,
    quick_check_mesh,
    register_profile_for_edge_modification,
)
from piecad._edge_modification import _profiles, fillet_2d

wave_3d = run_path(str(Path(__file__).with_name("wave.py")))["wave_3d"]


@pytest.mark.parametrize("length", [8, 10, 10.1, 47])
def test_wave_radius_and_half_wavelength(length):
    size = 4
    edge = ((0, 0, 0), (length, 0, 0), (0, -1, 0), (0, 0, -1))
    with pytest.warns(UserWarning, match="Zero overhang"):
        cutter = wave_3d(edge, size=size, overhang=0, segments=48)
    sections = cutter.transform(((0, 1, 0, 0), (0, 0, 1, 0), (1, 0, 0, length / 2)))
    waves = math.ceil(length / 10)
    half_wave = length / (2 * waves)
    assert half_wave <= 5

    for i in range(16 * waves + 1):
        x = min(length - 1e-7, i * half_wave / 8)
        section = sections.slice(x)
        expected = size * (0.5 + 0.5 * math.cos(math.pi * i / 8))
        if i % 16 == 8:
            assert section.area() == pytest.approx(0, abs=1e-8)
            continue
        bounds = section.bounding_box()
        assert bounds[2] + size / 2 == pytest.approx(expected, abs=1e-5)
        assert bounds[3] + size / 2 == pytest.approx(expected, abs=1e-5)

    assert len(cutter.decompose()) == waves + 1
    assert quick_check_mesh(*cutter.to_verts_and_faces()) == ""


def test_wave_trough_retains_only_external_overhang():
    edge = ((0, 0, 0), (20, 0, 0), (0, -1, 0), (0, 0, -1))
    cutter = wave_3d(edge, size=4, overhang=0.1, segments=48)
    sections = cutter.transform(((0, 1, 0, 0), (0, 0, 1, 0), (1, 0, 0, 10)))
    trough = sections.slice(5)

    assert trough.bounding_box() == pytest.approx((-2.1, -2.1, -2, -2), abs=1e-6)
    assert trough.area() == pytest.approx(0.01, abs=1e-6)
    assert len(cutter.decompose()) == 1
    assert quick_check_mesh(*cutter.to_verts_and_faces()) == ""


def test_wave_sections_match_fillet_at_peak_and_midpoint():
    edge = ((0, 0, 0), (20, 0, 0), (0, -1, 0), (0, 0, -1))
    with pytest.warns(UserWarning, match="Zero overhang"):
        cutter = wave_3d(edge, size=4, overhang=0, segments=48)
    sections = cutter.transform(((0, 1, 0, 0), (0, 0, 1, 0), (1, 0, 0, 10)))

    for x, radius in ((0, 4), (2.5, 2)):
        actual = sections.slice(x)
        expected = fillet_2d(size=radius, overhang=0, segments=48).translate(
            ((radius - 4) / 2, (radius - 4) / 2)
        )
        assert difference(actual, expected).area() == pytest.approx(0, abs=1e-6)
        assert difference(expected, actual).area() == pytest.approx(0, abs=1e-6)


def test_registered_wave_profile_modifies_straight_edges(monkeypatch):
    monkeypatch.setitem(_profiles, "wave", (None, None))
    register_profile_for_edge_modification("wave", wave_3d, None)
    block = cuboid((24, 24, 12))

    result = block.modify_edges("wave", size=2, segments=32)

    assert 0 < result.volume() < block.volume()
    assert len(result.decompose()) == 1
    assert quick_check_mesh(*result.to_verts_and_faces()) == ""
    with pytest.raises(ValidationError, match="mod_type"):
        cylinder(12, 12).modify_circular_edges("wave", (0, 0, 12), 12, size=2)
