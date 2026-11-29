import warnings
from pathlib import Path

import manifold3d as m
import numpy as np
import trimesh

from . import Obj3d, ValidationError


def _supported_kd(material):
    kd = material.get("kd")
    return (
        isinstance(kd, list)
        and len(kd) == 3
        and all(np.isfinite(value) and 0 <= value <= 1 for value in kd)
    )


def _has_transparency(material):
    for key, opaque in (("d", 1.0), ("tr", 0.0)):
        if key in material:
            values = material[key]
            try:
                if len(values) != 1 or float(values[0]) != opaque:
                    return True
            except ValueError:
                return True
    return "map_d" in material


def load_obj(filename):
    libraries = []
    used_materials = set()
    with open(filename, encoding="utf-8", errors="replace") as obj_file:
        for line in obj_file:
            parts = line.strip().split(maxsplit=1)
            if len(parts) == 2:
                if parts[0] == "mtllib":
                    libraries.append(parts[1])
                elif parts[0] == "usemtl":
                    used_materials.add(parts[1])

    if not libraries and not used_materials:
        return None

    materials = {}
    if len(libraries) > 1:
        warnings.warn(
            "OBJ import: Trimesh only reads the first material library.",
            stacklevel=2,
        )
    if libraries:
        try:
            resolver = trimesh.resolvers.FilePathResolver(filename)
            mtl_data = resolver[libraries[0]]
        except (OSError, ValueError) as exc:
            warnings.warn(
                f"OBJ import: cannot read material library: {exc}", stacklevel=2
            )
        else:
            materials = trimesh.exchange.obj.parse_mtl(mtl_data)
            if any(
                line.strip().lower().split(maxsplit=1)[:1] == ["map_kd"]
                for line in mtl_data.decode("utf-8", errors="replace").splitlines()
            ):
                warnings.warn(
                    "OBJ import: texture images are not imported; using MTL colors.",
                    stacklevel=2,
                )
    missing = used_materials - materials.keys()
    if missing:
        warnings.warn(
            f"OBJ import: undefined materials: {', '.join(sorted(missing))}",
            stacklevel=2,
        )
    valid_materials = set()
    for name in sorted(used_materials & materials.keys()):
        material = materials[name]
        if _supported_kd(material):
            valid_materials.add(name)
        else:
            warnings.warn(
                f"OBJ import: material {name!r} has no supported Kd color.",
                stacklevel=2,
            )
        if _has_transparency(material):
            warnings.warn(
                f"OBJ import: transparency in material {name!r} is not imported.",
                stacklevel=2,
            )

    scene = trimesh.exchange.load.load(
        filename, "obj", force="scene", process=False, validate=False
    )
    vertices = []
    faces = []
    face_colors = []
    vertex_count = 0
    observed_materials = set()
    for part in scene.dump():
        if not isinstance(part, trimesh.Trimesh):
            raise ValidationError("OBJ import: expected a triangle mesh.")
        vertices.append(part.vertices)
        faces.append(part.faces + vertex_count)
        vertex_count += len(part.vertices)
        visual = part.visual
        material = getattr(visual, "material", None)
        name = getattr(material, "name", None)
        if name in valid_materials:
            observed_materials.add(name)
            color = tuple(int(value) for value in material.diffuse[:3])
        else:
            color = None
        face_colors.extend([color] * len(part.faces))

    if not faces:
        raise ValidationError("OBJ file contains no mesh triangles.")
    if valid_materials - observed_materials:
        warnings.warn(
            "OBJ import: Trimesh did not load these material colors: "
            + ", ".join(sorted(valid_materials - observed_materials)),
            stacklevel=2,
        )
    mesh = trimesh.Trimesh(
        vertices=np.concatenate(vertices),
        faces=np.concatenate(faces),
        process=True,
        validate=False,
    )
    if len(mesh.faces) != len(face_colors):
        raise ValidationError("OBJ import: mesh processing changed the face count.")
    if not any(color is not None for color in face_colors):
        return None

    groups = {}
    for i, color in enumerate(face_colors):
        groups.setdefault(color, []).append(i)
    colors = list(groups)
    order = np.array([i for group in groups.values() for i in group], dtype=np.int64)
    counts = [len(group) for group in groups.values()]
    first_id = m.Manifold.reserve_ids(len(colors))
    run_index = np.concatenate(([0], np.cumsum(counts) * 3)).astype(np.uint64)
    original_ids = np.arange(first_id, first_id + len(colors), dtype=np.uint32)
    input_mesh = m.Mesh64(
        np.array(mesh.vertices, dtype=np.float64, order="C", copy=True),
        np.array(mesh.faces[order], dtype=np.uint64, order="C", copy=True),
        run_index=run_index,
        run_original_id=original_ids,
    )
    manifold = m.Manifold(input_mesh)
    if manifold.is_empty():
        raise ValidationError(f"Error creating Manifold: {manifold.status()}.")
    for original_id, color in zip(original_ids, colors):
        if color is not None:
            Obj3d.color_map[int(original_id)] = color
    return Obj3d(manifold)


def save_obj(filename, objects, face_colors):
    meshes = [obj.mo.to_mesh64() for obj in objects]
    if not any(
        original_id in Obj3d.color_map and mesh.run_index[i] < mesh.run_index[i + 1]
        for mesh in meshes
        for i, original_id in enumerate(mesh.run_original_id)
    ):
        return False

    scene = trimesh.Scene()
    colors_by_geometry = {}
    for i, mesh in enumerate(meshes):
        if len(mesh.tri_verts) == 0:
            continue
        name = f"mesh_{i}"
        mesh_output = trimesh.Trimesh(
            vertices=mesh.vert_properties[:, :3],
            faces=mesh.tri_verts,
            process=True,
            validate=False,
        )
        colors = face_colors(mesh)
        if len(mesh_output.faces) != len(colors):
            raise ValidationError("OBJ export: mesh processing changed the face count.")
        if not mesh_output.is_watertight:
            print("WARNING: output mesh is not watertight")
        scene.add_geometry(mesh_output, geom_name=name, node_name=name)
        colors_by_geometry[name] = colors

    ordered_colors = np.concatenate(
        [
            colors_by_geometry[scene.graph[node][1]]
            for node in scene.graph.nodes_geometry
        ]
    )
    text = trimesh.exchange.obj.export_obj(
        scene, include_color=False, include_normals=False, header=None, digits=17
    )
    color_names = {}
    material_data = []
    obj_lines = [f"mtllib {Path(filename).with_suffix('.mtl').name}"]
    face_index = 0
    current_color = None
    for line in text.splitlines():
        if line.startswith("f "):
            if face_index >= len(ordered_colors):
                raise ValidationError("OBJ export: unexpected number of triangles.")
            color = tuple(int(value) for value in ordered_colors[face_index])
            face_index += 1
            if color != current_color:
                if color not in color_names:
                    name = "color_{:02x}{:02x}{:02x}".format(*color)
                    material = trimesh.visual.material.SimpleMaterial(
                        name=name,
                        diffuse=(*color, 255),
                        ambient=(0, 0, 0, 255),
                        specular=(0, 0, 0, 255),
                    )
                    data, _ = material.to_obj()
                    material_data.append(data[f"{name}.mtl"].decode("utf-8"))
                    color_names[color] = name
                obj_lines.append(f"usemtl {color_names[color]}")
                current_color = color
        obj_lines.append(line)
    if face_index != len(ordered_colors):
        raise ValidationError("OBJ export: unexpected number of triangles.")
    Path(filename).with_suffix(".mtl").write_text(
        "\n\n".join(material_data) + "\n", encoding="utf-8"
    )
    Path(filename).write_text("\n".join(obj_lines) + "\n", encoding="utf-8")
    return True
