"""A small, dependency-free glTF 2.0 (GLB) writer for procedurally built plant scenes.

Meshes are unit shapes (box, cylinder) placed by node transforms, or explicit indexed
geometry (terrain, ribbons). Node `extras` carry the yont.io equipment id and the live-state
binding the viewer reads; they survive Blender's glTF import and export.
"""

import json
import math
import struct
from collections.abc import Sequence

Vec3 = tuple[float, float, float]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _normalize(v: Vec3) -> Vec3:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return (v[0] / n, v[1] / n, v[2] / n)


def rotation_from_y(direction: Vec3) -> list[float]:
    """Quaternion (x, y, z, w) turning the +Y axis onto `direction`."""
    d = _normalize(direction)
    dot = d[1]
    if dot > 0.999999:
        return [0.0, 0.0, 0.0, 1.0]
    if dot < -0.999999:
        return [1.0, 0.0, 0.0, 0.0]
    axis = _normalize(_cross((0.0, 1.0, 0.0), d))
    half = math.acos(dot) / 2
    s = math.sin(half)
    return [axis[0] * s, axis[1] * s, axis[2] * s, math.cos(half)]


def rotation_about_y(angle: float) -> list[float]:
    return [0.0, math.sin(angle / 2), 0.0, math.cos(angle / 2)]


class Gltf:
    def __init__(self, generator: str):
        self.doc = {
            "asset": {"version": "2.0", "generator": generator},
            "scene": 0,
            "scenes": [{"nodes": []}],
            "nodes": [],
            "meshes": [],
            "materials": [],
            "buffers": [{}],
            "bufferViews": [],
            "accessors": [],
        }
        self.binary = bytearray()
        self.materials: dict[str, int] = {}
        self._unit: dict[tuple[str, str], int] = {}

    # -- buffers -----------------------------------------------------------------------
    def _accessor(self, values: Sequence[float], kind: str, component: int, fmt: str, target: int) -> int:
        data = struct.pack("<" + fmt * len(values), *values)
        offset = len(self.binary)
        self.binary.extend(data)
        self.binary.extend(b"\0" * (-len(self.binary) % 4))
        view = len(self.doc["bufferViews"])
        self.doc["bufferViews"].append(
            {"buffer": 0, "byteOffset": offset, "byteLength": len(data), "target": target}
        )
        size = {"VEC2": 2, "VEC3": 3, "VEC4": 4, "SCALAR": 1}[kind]
        accessor = {
            "bufferView": view,
            "componentType": component,
            "count": len(values) // size,
            "type": kind,
        }
        if kind == "VEC3":
            accessor["min"] = [min(values[i::3]) for i in range(3)]
            accessor["max"] = [max(values[i::3]) for i in range(3)]
        self.doc["accessors"].append(accessor)
        return len(self.doc["accessors"]) - 1

    # -- materials -----------------------------------------------------------------------
    def material(
        self,
        name: str,
        color: Sequence[float],
        metallic: float = 0.0,
        roughness: float = 0.8,
        alpha: float = 1.0,
        emissive: Sequence[float] | None = None,
        vertex_colors: bool = False,
        extras: dict | None = None,
    ) -> int:
        if name in self.materials:
            return self.materials[name]
        material = {
            "name": name,
            "pbrMetallicRoughness": {
                "baseColorFactor": [*color[:3], alpha],
                "metallicFactor": metallic,
                "roughnessFactor": roughness,
            },
        }
        if alpha < 1.0:
            material["alphaMode"] = "BLEND"
            material["doubleSided"] = True
        if emissive:
            material["emissiveFactor"] = list(emissive)
        if vertex_colors:
            material["extras"] = {"vertexColors": True}
        if extras:
            material["extras"] = {**material.get("extras", {}), **extras}
        self.doc["materials"].append(material)
        self.materials[name] = len(self.doc["materials"]) - 1
        return self.materials[name]

    # -- meshes --------------------------------------------------------------------------
    def mesh(
        self,
        name: str,
        positions: Sequence[float],
        normals: Sequence[float],
        indices: Sequence[int],
        material: int,
        colors: Sequence[float] | None = None,
        uvs: Sequence[float] | None = None,
        custom: dict[str, Sequence[float]] | None = None,
    ) -> int:
        """Indexed triangles; `custom` adds float VEC3 attributes (names start with "_", e.g. "_WEATHER")."""
        attributes = {
            "POSITION": self._accessor(positions, "VEC3", 5126, "f", 34962),
            "NORMAL": self._accessor(normals, "VEC3", 5126, "f", 34962),
        }
        if colors is not None:
            attributes["COLOR_0"] = self._accessor(colors, "VEC3", 5126, "f", 34962)
        if uvs is not None:
            attributes["TEXCOORD_0"] = self._accessor(uvs, "VEC2", 5126, "f", 34962)
        for attribute, values in (custom or {}).items():
            attributes[attribute] = self._accessor(values, "VEC3", 5126, "f", 34962)
        primitive = {"attributes": attributes, "indices": self._accessor(indices, "SCALAR", 5125, "I", 34963)}
        primitive["material"] = material
        self.doc["meshes"].append({"name": name, "primitives": [primitive]})
        return len(self.doc["meshes"]) - 1

    def flat_mesh(
        self, name: str, points: Sequence[Vec3], faces: Sequence[tuple[int, int, int]], material: int
    ) -> int:
        """Faceted mesh: every triangle gets its own vertices and face normal."""
        positions, normals, indices = [], [], []
        for face in faces:
            a, b, c = (points[i] for i in face)
            n = _normalize(_cross(tuple(b[i] - a[i] for i in range(3)), tuple(c[i] - a[i] for i in range(3))))
            for p in (a, b, c):
                indices.append(len(positions) // 3)
                positions.extend(p)
                normals.extend(n)
        return self.mesh(name, positions, normals, indices, material)

    def unit_mesh(self, shape: str, material_name: str) -> int:
        key = (shape, material_name)
        if key not in self._unit:
            material = self.materials[material_name]
            if shape == "box":
                self._unit[key] = self.flat_mesh(f"box/{material_name}", _BOX_POINTS, _BOX_FACES, material)
            elif shape == "cylinder":
                self._unit[key] = self._cylinder(f"cylinder/{material_name}", material)
            else:
                raise ValueError(shape)
        return self._unit[key]

    def _cylinder(self, name: str, material: int, sides: int = 28) -> int:
        """Unit cylinder (diameter 1, height 1, axis Y) with smooth sides and flat caps."""
        positions, normals, indices = [], [], []
        for k in range(sides + 1):
            a = 2 * math.pi * k / sides
            x, z = math.cos(a), math.sin(a)
            positions += [0.5 * x, -0.5, 0.5 * z, 0.5 * x, 0.5, 0.5 * z]
            normals += [x, 0, z, x, 0, z]
        for k in range(sides):
            i = 2 * k
            indices += [i, i + 1, i + 3, i, i + 3, i + 2]
        for y, ny in ((-0.5, -1.0), (0.5, 1.0)):
            center = len(positions) // 3
            positions += [0, y, 0]
            normals += [0, ny, 0]
            for k in range(sides + 1):
                a = 2 * math.pi * k / sides
                positions += [0.5 * math.cos(a), y, 0.5 * math.sin(a)]
                normals += [0, ny, 0]
            for k in range(sides):
                p, q = center + 1 + k, center + 2 + k
                indices += [center, p, q] if ny < 0 else [center, q, p]  # counter-clockwise outward
        return self.mesh(name, positions, normals, indices, material)

    # -- nodes ---------------------------------------------------------------------------
    def node(
        self,
        name: str,
        mesh: int | None = None,
        translation: Sequence[float] | None = None,
        rotation: Sequence[float] | None = None,
        scale: Sequence[float] | None = None,
        extras: dict | None = None,
        parent: int | None = None,
    ) -> int:
        node: dict = {"name": name}
        if mesh is not None:
            node["mesh"] = mesh
        if translation is not None:
            node["translation"] = [round(float(v), 4) for v in translation]
        if rotation is not None:
            node["rotation"] = [round(float(v), 6) for v in rotation]
        if scale is not None:
            node["scale"] = [round(float(v), 4) for v in scale]
        if extras:
            node["extras"] = extras
        index = len(self.doc["nodes"])
        self.doc["nodes"].append(node)
        if parent is None:
            self.doc["scenes"][0]["nodes"].append(index)
        else:
            self.doc["nodes"][parent].setdefault("children", []).append(index)
        return index

    def box(self, name, center, size, material, rotation=None, extras=None, parent=None) -> int:
        return self.node(name, self.unit_mesh("box", material), center, rotation, size, extras, parent)

    def cylinder(
        self, name, center, diameter, height, material, rotation=None, extras=None, parent=None
    ) -> int:
        size = (diameter, height, diameter)
        return self.node(name, self.unit_mesh("cylinder", material), center, rotation, size, extras, parent)

    def pipe(
        self, name, start: Vec3, end: Vec3, diameter: float, material: str, extras=None, parent=None
    ) -> int:
        """Cylinder from `start` to `end`."""
        d = tuple(end[i] - start[i] for i in range(3))
        length = math.sqrt(sum(x * x for x in d))
        center = tuple((start[i] + end[i]) / 2 for i in range(3))
        return self.cylinder(name, center, diameter, length, material, rotation_from_y(d), extras, parent)

    def to_glb(self) -> bytes:
        self.doc["buffers"][0]["byteLength"] = len(self.binary)
        encoded = json.dumps(self.doc, separators=(",", ":"), ensure_ascii=False).encode()
        encoded += b" " * (-len(encoded) % 4)
        total = 12 + 8 + len(encoded) + 8 + len(self.binary)
        return (
            struct.pack("<III", 0x46546C67, 2, total)
            + struct.pack("<II", len(encoded), 0x4E4F534A)
            + encoded
            + struct.pack("<II", len(self.binary), 0x004E4942)
            + bytes(self.binary)
        )


def read_glb(blob: bytes) -> dict:
    """Return the JSON chunk of a GLB, checking the container layout."""
    magic, version, length = struct.unpack_from("<III", blob, 0)
    if magic != 0x46546C67 or version != 2 or length != len(blob):
        raise ValueError("not a glTF 2.0 binary")
    size, kind = struct.unpack_from("<II", blob, 12)
    if kind != 0x4E4F534A:
        raise ValueError("first chunk is not JSON")
    return json.loads(blob[20 : 20 + size])


_BOX_POINTS = [
    (-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (-0.5, 0.5, -0.5),
    (-0.5, -0.5, 0.5), (0.5, -0.5, 0.5), (0.5, 0.5, 0.5), (-0.5, 0.5, 0.5),
]  # fmt: skip
_BOX_FACES = [
    (0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
    (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7),
]  # fmt: skip
