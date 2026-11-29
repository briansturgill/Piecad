# Geomview OFF: http://www.geomview.org/docs/html/OFF.html
# Face colors: https://people.sc.fsu.edu/~jburkardt/data/off/off.html

import io
import warnings

import numpy as np
import trimesh

from . import Obj3d, ValidationError
from .utilities import _face_colors, _obj3d_from_colored_mesh


def _face_color(values):
    if not values:
        return None
    if len(values) == 1:
        warnings.warn(
            "OFF import: indexed face colors are not supported.", stacklevel=3
        )
        return None
    if len(values) not in (3, 4):
        raise ValidationError("OFF import: expected RGB or RGBA face color.")
    try:
        rgb = [float(value) for value in values[:3]]
        normalized = any("." in value or "e" in value.lower() for value in values[:3])
        limit = 1 if normalized else 255
        if not all(np.isfinite(value) and 0 <= value <= limit for value in rgb):
            raise ValueError("RGB values out of range")
        if not normalized and not all(value.is_integer() for value in rgb):
            raise ValueError("RGB values must be integers")
        color = tuple(round(value * 255) if normalized else int(value) for value in rgb)
        if len(values) == 4:
            alpha = float(values[3])
            alpha_float = "." in values[3] or "e" in values[3].lower()
            alpha_limit = 1 if alpha_float or normalized else 255
            if not np.isfinite(alpha) or not 0 <= alpha <= alpha_limit:
                raise ValueError("alpha out of range")
            if alpha != alpha_limit:
                warnings.warn(
                    "OFF import: face transparency is not imported.", stacklevel=3
                )
    except ValueError as exc:
        raise ValidationError(f"OFF import: invalid face color: {exc}.") from exc
    return color


def load_off(filename):
    with open(filename, encoding="utf-8") as file:
        text = file.read()
    lines = [line.split("#", 1)[0].strip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    if not lines:
        return None
    header = lines[0].split(maxsplit=1)
    if header[0] not in ("OFF", "COFF"):
        return None
    if len(header) == 2:
        lines[0:1] = [header[0], header[1]]
    if len(lines) < 2:
        raise ValidationError("OFF import: missing vertex and face counts.")
    try:
        counts = lines[1].split()
        vertex_count, face_count = int(counts[0]), int(counts[1])
        if vertex_count < 0 or face_count < 0:
            raise ValueError("negative vertex or face count")
    except (ValueError, IndexError) as exc:
        raise ValidationError("OFF import: invalid vertex or face counts.") from exc
    if len(lines) < 2 + vertex_count + face_count:
        raise ValidationError("OFF import: missing vertices or faces.")
    vertex_lines = lines[2 : 2 + vertex_count]
    if any(len(line.split()) > 3 for line in vertex_lines):
        warnings.warn("OFF import: vertex colors are not imported.", stacklevel=2)
    face_lines = lines[2 + vertex_count : 2 + vertex_count + face_count]
    polygons = []
    polygon_colors = []
    for line in face_lines:
        values = line.split()
        try:
            count = int(values[0])
            if count < 3 or len(values) < count + 1:
                raise ValueError("invalid face vertex count")
            polygon = [int(value) for value in values[1 : count + 1]]
            if any(index < 0 or index >= vertex_count for index in polygon):
                raise ValueError("face vertex index out of range")
        except (ValueError, IndexError) as exc:
            raise ValidationError(f"OFF import: invalid face: {exc}.") from exc
        polygons.append(polygon)
        polygon_colors.append(_face_color(values[count + 1 :]))

    if not any(color is not None for color in polygon_colors):
        return None
    vertices_only = f"OFF\n{vertex_count} 0 0\n" + "\n".join(vertex_lines)
    source = trimesh.exchange.off.load_off(io.StringIO(vertices_only))
    triangles = []
    colors = []
    for polygon, color in zip(polygons, polygon_colors):
        faces = (
            [polygon]
            if len(polygon) == 3
            else trimesh.geometry.triangulate_quads([polygon])
        )
        triangles.extend(faces)
        colors.extend([color] * len(faces))
    mesh = trimesh.Trimesh(
        vertices=source["vertices"],
        faces=np.array(triangles, dtype=np.int64),
        process=True,
        validate=False,
    )
    if len(mesh.faces) != len(colors):
        raise ValidationError("OFF import: mesh processing changed the face count.")
    return _obj3d_from_colored_mesh(mesh.vertices, mesh.faces, colors)


def save_off(filename, objects):
    meshes = [obj.mo.to_mesh64() for obj in objects]
    has_colors = any(
        original_id in Obj3d.color_map and mesh.run_index[i] < mesh.run_index[i + 1]
        for mesh in meshes
        for i, original_id in enumerate(mesh.run_original_id)
    )
    vertices = []
    faces = []
    colors = []
    vertex_count = 0
    for mesh in meshes:
        if len(mesh.tri_verts) == 0:
            continue
        part = trimesh.Trimesh(
            vertices=mesh.vert_properties[:, :3],
            faces=mesh.tri_verts,
            process=True,
            validate=False,
        )
        if len(part.faces) != len(mesh.tri_verts):
            raise ValidationError("OFF export: mesh processing changed the face count.")
        if not part.is_watertight:
            print("WARNING: output mesh is not watertight")
        vertices.append(part.vertices)
        faces.append(part.faces + vertex_count)
        vertex_count += len(part.vertices)
        if has_colors:
            colors.extend(_face_colors(mesh))
    if not faces:
        raise ValidationError("OFF export: no mesh triangles.")
    mesh = trimesh.Trimesh(
        vertices=np.concatenate(vertices), faces=np.concatenate(faces), process=False
    )
    lines = trimesh.exchange.off.export_off(mesh, digits=17).splitlines()
    if has_colors:
        start = 2 + len(mesh.vertices)
        if len(lines) - start != len(colors):
            raise ValidationError("OFF export: unexpected number of triangles.")
        for i, color in enumerate(colors):
            lines[start + i] += " " + " ".join(str(int(value)) for value in color)
    with open(filename, "w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
