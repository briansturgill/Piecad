"""Explore Manifold smoothing and refinement with the Piecad viewer."""

import manifold3d as m

from piecad import Obj3d, view, view_all_now


def examples():
    sphere = m.Manifold.sphere(10, 8)
    yield "Sphere: coarse control mesh", sphere
    yield "Sphere: refined without smoothing", sphere.refine(4)
    yield (
        "Sphere: smooth_out and adaptive refinement",
        sphere.smooth_out(80, 0).refine_to_tolerance(0.1),
    )
    yield (
        "Sphere: calculated normals and refinement",
        sphere.calculate_normals(0, 180).smooth_by_normals(0).refine(4),
    )
    yield (
        "Sphere: smooth from Mesh64 and refine to length",
        m.Manifold.smooth(sphere.to_mesh64()).refine_to_length(2),
    )

    cylinder = m.Manifold.cylinder(20, 10, 10, 12, True)
    yield "Cylinder: coarse control mesh", cylinder
    yield (
        "Cylinder: sharp rims",
        cylinder.smooth_out(60, 0).refine_to_length(2),
    )
    yield (
        "Cylinder: softened rims",
        cylinder.smooth_out(60, 0.5).refine_to_length(2),
    )

    tetrahedron = m.Manifold.tetrahedron().scale((10, 10, 10))
    yield "Tetrahedron: control mesh", tetrahedron
    yield (
        "Tetrahedron: smoothed and refined",
        tetrahedron.smooth_out(180, 0).refine(6),
    )


def main():
    for title, solid in examples():
        status = solid.status()
        if status != m.Error.NoError:
            raise RuntimeError(f"{title}: {status}")
        print(f"{title}: {solid.num_tri()} triangles")
        view(Obj3d(solid), title)
    view_all_now()


if __name__ == "__main__":
    main()
