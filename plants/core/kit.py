"""Hard-surface kit: chamfered blocks, beams, cylinders and extruded profiles, merged per material.

A structure is written in its own frame: `a` along it, `h` up (scene y, metres) and `b` across,
placed at an origin with a heading the same way as `plants.hes.scene.Place` (+a turned to the
heading, +b to its left). Each part names a surface of the structure library
(`plants.assets.structures`) and a tint, or a plain scene material (`material=`, e.g. glass).

What the viewer gets per face:
- UVs in metres from a planar basis of the face, taken in the structure frame: on walls u runs
  level and v up, on flat tops u along `a`; so a texture lines up across the parts of one
  structure and board marks or corrugations run the way they do on site.
- `_WEATHER` = (ground, top, water line) in scene y: grime near the ground, streaks running
  down from the part's top edge, a dark wet band below the water line.

Parts are merged per (group, material): one draw call per material of each structure, plus one
per group that carries its own extras (an `equipmentId`, a `bind`).
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence

import numpy as np

from .gltf import Gltf

NO_WATER = -1.0e4
UP = np.array([0.0, 1.0, 0.0])


def yaw(angle: float) -> np.ndarray:
    """Rotation about the up axis, +a towards +b."""
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, 0.0, -s], [0.0, 1.0, 0.0], [s, 0.0, c]])


def axes(direction, up=(0.0, 1.0, 0.0)) -> np.ndarray:
    """Rotation whose first axis is `direction`, second as close to `up` as it can be."""
    ex = np.asarray(direction, float)
    ex = ex / np.linalg.norm(ex)
    hint = np.asarray(up, float)
    if abs(ex @ hint) > 0.999:
        hint = np.array([1.0, 0.0, 0.0]) if abs(ex[0]) < 0.9 else np.array([0.0, 0.0, 1.0])
    ez = np.cross(ex, hint)
    ez /= np.linalg.norm(ez)
    ey = np.cross(ez, ex)
    return np.stack([ex, ey, ez], axis=1)


def _earclip(points: np.ndarray) -> list[tuple[int, int, int]]:
    """Triangles of a simple counter-clockwise polygon (2D)."""
    index = list(range(len(points)))
    triangles = []

    def inside(p, a, b, c) -> bool:
        def side(p1, p2, p3):
            return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])

        d1, d2, d3 = side(p, a, b), side(p, b, c), side(p, c, a)
        return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))

    guard = 0
    while len(index) > 3 and guard < 10000:
        guard += 1
        for k in range(len(index)):
            i0, i1, i2 = index[k - 1], index[k], index[(k + 1) % len(index)]
            a, b, c = points[i0], points[i1], points[i2]
            if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) <= 1e-12:
                continue  # reflex or flat corner
            if any(inside(points[j], a, b, c) for j in index if j not in (i0, i1, i2)):
                continue
            triangles.append((i0, i1, i2))
            index.pop(k)
            break
        else:
            break
    if len(index) == 3:
        triangles.append(tuple(index))
    return triangles


class Kit:
    def __init__(
        self,
        g: Gltf,
        name: str,
        origin: tuple[float, float],
        heading: float,
        ground: float,
        water: float = NO_WATER,
        extras: dict | None = None,
    ):
        self.g, self.name = g, name
        self.ox, self.oz, self.heading = origin[0], origin[1], heading
        self.ground, self.water = ground, water  # scene y
        self.buffers: dict[tuple, dict[str, list]] = defaultdict(
            lambda: {"p": [], "n": [], "uv": [], "w": [], "i": []}
        )
        self.extras: dict[str, dict] = {"": extras} if extras else {}  # "" is the default group
        self.path: list[str] | None = None  # part-tree branch of the kit's parts (extras `path`)

    # -- frame -------------------------------------------------------------------------------
    def world(self, a: float, b: float) -> tuple[float, float]:
        c, s = math.cos(self.heading), math.sin(self.heading)
        return self.ox + a * c - b * s, self.oz + a * s + b * c

    def group(self, name: str, extras: dict) -> str:
        """A part group drawn as its own node with these extras (equipment, binds)."""
        self.extras[name] = extras
        return name

    # -- materials ---------------------------------------------------------------------------
    def _material(self, surface: str | None, tint, metal: float, rough: float, material: str | None) -> int:
        if material:
            return self.g.materials[material]
        tint = tuple(round(float(v), 3) for v in tint)
        name = f"{surface} {tint[0]:.3f},{tint[1]:.3f},{tint[2]:.3f} m{metal:.2f} r{rough:.2f}"
        return self.g.material(name, tint, metal, rough, extras={"surface": surface})

    # -- faces -------------------------------------------------------------------------------
    def _polygons(self, key, verts: np.ndarray, polygons, outward, weather):
        """Flat polygons (index lists into `verts`, structure frame) with outward hints."""
        buf = self.buffers[key]
        for poly, out in zip(polygons, outward, strict=True):
            pts = verts[list(poly)]
            normal = np.zeros(3)
            for k in range(len(pts)):  # Newell's normal of the polygon
                p, q = pts[k], pts[(k + 1) % len(pts)]
                normal += np.array(
                    [
                        (p[1] - q[1]) * (p[2] + q[2]),
                        (p[2] - q[2]) * (p[0] + q[0]),
                        (p[0] - q[0]) * (p[1] + q[1]),
                    ]
                )
            length = np.linalg.norm(normal)
            if length < 1e-10:
                continue
            normal /= length
            if normal @ np.asarray(out) < 0:
                pts, normal = pts[::-1], -normal
            self._flat(buf, pts, normal, weather, fan=True)

    def _flat(self, buf, pts: np.ndarray, normal: np.ndarray, weather, fan: bool, triangles=None):
        if abs(normal[1]) > 0.9:
            u_axis, v_axis = np.array([1.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0])
        else:
            u_axis = np.cross(UP, normal)
            u_axis /= np.linalg.norm(u_axis)
            v_axis = np.cross(normal, u_axis)
        base = len(buf["p"]) // 3
        for p in pts:
            buf["p"].extend(p)
            buf["n"].extend(normal)
            buf["uv"].extend((float(p @ u_axis), float(p @ v_axis)))
            buf["w"].extend(weather)
        if triangles is None:
            triangles = [(0, k, k + 1) for k in range(1, len(pts) - 1)]
        for t in triangles:
            buf["i"].extend(base + j for j in t)

    def _weather(self, verts: np.ndarray, ground, top, water) -> tuple[float, float, float]:
        return (
            self.ground if ground is None else ground,
            float(verts[:, 1].max()) if top is None else top,
            self.water if water is None else water,
        )

    # -- parts -------------------------------------------------------------------------------
    def block(
        self,
        center,
        size,
        surface="formed_concrete",
        tint=(1.0, 1.0, 1.0),
        rot=None,
        chamfer=0.03,
        metal=0.0,
        rough=1.0,
        material=None,
        group="",
        ground=None,
        top=None,
        water=None,
    ):
        """A box with chamfered edges (`chamfer` m, 0 for sharp); `rot` turns it about its centre."""
        hx, hy, hz = (max(float(v) / 2, 1e-4) for v in size)
        c = min(chamfer, 0.45 * min(hx, hy, hz))
        rot = np.eye(3) if rot is None else np.asarray(rot)
        center = np.asarray(center, float)
        key = (group, self._material(surface, tint, metal, rough, material))
        if c <= 1e-4:
            corners = np.array(
                [[sx * hx, sy * hy, sz * hz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
            )
            verts = corners @ rot.T + center
            faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
            outs = [rot @ v for v in ((-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1))]
            self._polygons(key, verts, faces, outs, self._weather(verts, ground, top, water))
            return
        h = np.array([hx, hy, hz])
        index, pts = {}, []
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    s = np.array([sx, sy, sz])
                    for axis in range(3):
                        p = s * (h - c)
                        p[axis] = s[axis] * h[axis]
                        index[(sx, sy, sz, axis)] = len(pts)
                        pts.append(p)
        pts = np.array(pts)
        faces, outs = [], []
        for axis in range(3):  # main faces
            others = [k for k in range(3) if k != axis]
            for sign in (-1, 1):
                ring = []
                for s1, s2 in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    s = [0, 0, 0]
                    s[axis], s[others[0]], s[others[1]] = sign, s1, s2
                    ring.append(index[(*s, axis)])
                faces.append(ring)
                out = np.zeros(3)
                out[axis] = sign
                outs.append(out)
        for a1 in range(3):  # edge chamfers
            for a2 in range(a1 + 1, 3):
                free = 3 - a1 - a2
                for s1 in (-1, 1):
                    for s2 in (-1, 1):
                        quad = []
                        for sf in (-1, 1):
                            s = [0, 0, 0]
                            s[a1], s[a2], s[free] = s1, s2, sf
                            quad.append(index[(*s, a1)] if sf < 0 else index[(*s, a2)])
                            quad.append(index[(*s, a2)] if sf < 0 else index[(*s, a1)])
                        faces.append(quad)
                        out = np.zeros(3)
                        out[a1], out[a2] = s1, s2
                        outs.append(out)
        for sx in (-1, 1):  # corner triangles
            for sy in (-1, 1):
                for sz in (-1, 1):
                    faces.append([index[(sx, sy, sz, k)] for k in range(3)])
                    outs.append(np.array([sx, sy, sz], float))
        verts = pts @ rot.T + center
        self._polygons(key, verts, faces, [rot @ o for o in outs], self._weather(verts, ground, top, water))

    def polygon(
        self,
        points,
        surface="paint",
        tint=(1.0, 1.0, 1.0),
        metal=0.0,
        rough=1.0,
        material=None,
        group="",
        ground=None,
        top=None,
        water=None,
    ):
        """A flat polygon through `points` (planar, convex), one-sided unless its material is
        double-sided (see-through materials are)."""
        verts = np.asarray(points, float)
        key = (group, self._material(surface, tint, metal, rough, material))
        normal = np.cross(verts[1] - verts[0], verts[2] - verts[0])
        self._polygons(
            key, verts, [list(range(len(verts)))], [normal], self._weather(verts, ground, top, water)
        )

    def beam(self, p0, p1, width, depth, surface="paint", up=(0.0, 1.0, 0.0), **kw):
        """A block from p0 to p1: `depth` towards `up`, `width` across."""
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        length = float(np.linalg.norm(p1 - p0))
        kw.setdefault("chamfer", min(0.01, 0.2 * min(width, depth)))
        self.block((p0 + p1) / 2, (length, depth, width), surface, rot=axes(p1 - p0, up), **kw)

    def cylinder(
        self,
        p0,
        p1,
        radius,
        surface="paint",
        tint=(1.0, 1.0, 1.0),
        radius1=None,
        sides=16,
        caps=True,
        metal=0.0,
        rough=1.0,
        material=None,
        group="",
        ground=None,
        top=None,
        water=None,
    ):
        """A (tapered) cylinder from p0 to p1 with smooth sides; UVs wrap round it in metres."""
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        r1 = radius if radius1 is None else radius1
        frame = axes(p1 - p0)
        ex, ey, ez = frame[:, 0], frame[:, 1], frame[:, 2]
        length = float(np.linalg.norm(p1 - p0))
        key = (group, self._material(surface, tint, metal, rough, material))
        buf = self.buffers[key]
        allpts = np.array([p0 + radius * ey, p1 + r1 * ey, p0 - radius * ey, p1 - r1 * ey])
        weather = self._weather(allpts, ground, top, water)
        slope = (radius - r1) / length if length else 0.0
        base = len(buf["p"]) // 3
        for k in range(sides + 1):
            t = 2 * math.pi * k / sides
            radial = math.cos(t) * ey + math.sin(t) * ez
            normal = radial + slope * ex
            normal /= np.linalg.norm(normal)
            for p, r, v in ((p0, radius, 0.0), (p1, r1, length)):
                buf["p"].extend(p + r * radial)
                buf["n"].extend(normal)
                buf["uv"].extend((t * max(radius, r1), v))
                buf["w"].extend(weather)
        for k in range(sides):
            i = base + 2 * k
            buf["i"].extend((i, i + 2, i + 1, i + 1, i + 2, i + 3))
        if caps:
            for p, r, sign in ((p0, radius, -1.0), (p1, r1, 1.0)):
                if r <= 1e-4:
                    continue
                ring = np.array(
                    [
                        p
                        + r
                        * (math.cos(2 * math.pi * k / sides) * ey + math.sin(2 * math.pi * k / sides) * ez)
                        for k in range(sides)
                    ]
                )
                self._polygons(key, ring, [list(range(sides))], [sign * ex], weather)

    def tube(
        self,
        points,
        radii,
        surface="paint",
        tint=(1.0, 1.0, 1.0),
        sides=24,
        caps=(True, True),
        metal=0.0,
        rough=1.0,
        material=None,
        group="",
        ground=None,
        top=None,
        water=None,
    ):
        """One seamless tube swept along `points` (a polyline, structure frame) with a radius per
        point: bends and tapers without the wedge gaps that a chain of cylinders leaves on the
        outside of each bend. Rings follow a parallel-transported frame (no twist); smooth
        normals; UVs wrap round it and run along it in metres. `caps` closes the (start, end)."""
        pts = np.asarray(points, float)
        rad = np.broadcast_to(np.asarray(radii, float), (len(pts),))
        seg = np.diff(pts, axis=0)
        lengths = np.linalg.norm(seg, axis=1)
        keep = np.concatenate([[True], lengths > 1e-6])  # drop repeated points
        pts, rad = pts[keep], rad[keep]
        if len(pts) < 2:
            return
        seg = np.diff(pts, axis=0)
        unit = seg / np.linalg.norm(seg, axis=1, keepdims=True)
        tangents = np.vstack([unit[:1], unit[:-1] + unit[1:], unit[-1:]])
        tangents /= np.linalg.norm(tangents, axis=1, keepdims=True)
        # Parallel transport of the first frame along the tangents.
        seed = np.array([0.0, 1.0, 0.0]) if abs(tangents[0][1]) < 0.9 else np.array([1.0, 0.0, 0.0])
        n1 = np.cross(tangents[0], seed)
        n1 /= np.linalg.norm(n1)
        frames = []
        for k, t in enumerate(tangents):
            if k:
                n1 = n1 - (n1 @ t) * t
                n1 /= np.linalg.norm(n1)
            frames.append((n1.copy(), np.cross(t, n1)))
        along = np.concatenate([[0.0], np.cumsum(np.linalg.norm(seg, axis=1))])
        key = (group, self._material(surface, tint, metal, rough, material))
        buf = self.buffers[key]
        span = np.array([pts.min(axis=0) - rad.max(), pts.max(axis=0) + rad.max()])
        weather = self._weather(span, ground, top, water)
        wrap = float(rad.mean())
        base = len(buf["p"]) // 3
        for k, (p, r, (e1, e2)) in enumerate(zip(pts, rad, frames, strict=True)):
            for j in range(sides + 1):
                a = 2 * math.pi * j / sides
                radial = math.cos(a) * e1 + math.sin(a) * e2
                buf["p"].extend(p + r * radial)
                buf["n"].extend(radial)
                buf["uv"].extend((a * wrap, float(along[k])))
                buf["w"].extend(weather)
        ring = sides + 1
        for k in range(len(pts) - 1):
            for j in range(sides):
                i = base + k * ring + j
                buf["i"].extend((i, i + 1, i + ring, i + 1, i + ring + 1, i + ring))
        for end, (p, r, t, (e1, e2)) in enumerate(
            ((pts[0], rad[0], -tangents[0], frames[0]), (pts[-1], rad[-1], tangents[-1], frames[-1]))
        ):
            if not caps[end] or r <= 1e-4:
                continue
            cap = np.array(
                [
                    p + r * (math.cos(2 * math.pi * j / sides) * e1 + math.sin(2 * math.pi * j / sides) * e2)
                    for j in range(sides)
                ]
            )
            self._polygons(key, cap, [list(range(sides))], [t], weather)

    def prism(
        self,
        profile: Sequence[tuple[float, float]],
        axis: str,
        at: float,
        depth: float,
        surface="formed_concrete",
        **kw,
    ):
        """A polygon in the plane across `axis` ('a', 'b' or 'h'), extruded from `at` by `depth`.

        The profile is (b, h) for axis 'a', (a, h) for axis 'b' and (a, b) for axis 'h' (a plan
        outline extruded upwards); any simple polygon works (gable walls, stair flights, sloped
        copings, blade sections).
        """
        prof = np.asarray(profile, float)
        area = 0.5 * sum(prof[k - 1, 0] * prof[k, 1] - prof[k, 0] * prof[k - 1, 1] for k in range(len(prof)))
        if area < 0:
            prof = prof[::-1]
        n = len(prof)

        def lift(points2d, along):
            if axis == "a":
                return np.array([[along, h, b] for b, h in points2d])
            if axis == "h":
                return np.array([[a, along, b] for a, b in points2d])
            return np.array([[a, h, along] for a, h in points2d])

        e3 = {"a": np.array([1.0, 0.0, 0.0]), "h": np.array([0.0, 1.0, 0.0])}.get(
            axis, np.array([0.0, 0.0, 1.0])
        )
        front, back = lift(prof, at), lift(prof, at + depth)
        group = kw.pop("group", "")
        ground, top, water = kw.pop("ground", None), kw.pop("top", None), kw.pop("water", None)
        key = (
            group,
            self._material(
                surface,
                kw.pop("tint", (1.0, 1.0, 1.0)),
                kw.pop("metal", 0.0),
                kw.pop("rough", 1.0),
                kw.pop("material", None),
            ),
        )
        verts = np.vstack([front, back])
        weather = self._weather(verts, ground, top, water)
        buf = self.buffers[key]
        tris = _earclip(prof)
        sign = 1.0 if depth >= 0 else -1.0
        # Caps: the profile is counter-clockwise in its own (first, second) axes; which way that
        # faces in 3D depends on the axis, so orient each cap by its normal.
        for pts, outward in ((front, -sign * e3), (back, sign * e3)):
            normal = np.cross(pts[tris[0][1]] - pts[tris[0][0]], pts[tris[0][2]] - pts[tris[0][0]])
            flip = normal @ outward < 0
            self._flat(
                buf,
                pts,
                outward / np.linalg.norm(outward),
                weather,
                fan=False,
                triangles=[(t[0], t[2], t[1]) if flip else t for t in tris],
            )
        for k in range(n):  # sides, outward to the right of each counter-clockwise edge
            j = (k + 1) % n
            d = prof[j] - prof[k]
            out2 = np.array([d[1], -d[0]])
            out = lift([out2], 0.0)[0] - lift([(0.0, 0.0)], 0.0)[0]
            self._polygons(key, verts, [[k, j, n + j, n + k]], [out], weather)

    # -- output ------------------------------------------------------------------------------
    def meshes(self) -> list[tuple[str, int, dict | None]]:
        """Write the merged meshes (placed by the kit's origin and heading) without nodes; returns
        (label, mesh index, extras: the part's name and the group's) per mesh, for callers that build their own node tree
        (a kit at origin (0, 0), heading 0 gives meshes in its own frame, ready to share)."""
        c, s = math.cos(self.heading), math.sin(self.heading)
        rot = np.array([[c, 0.0, -s], [0.0, 1.0, 0.0], [s, 0.0, c]])
        out = []
        for (group, material), buf in sorted(self.buffers.items(), key=lambda kv: (kv[0][0], kv[0][1])):
            if not buf["i"]:
                continue
            p = np.asarray(buf["p"]).reshape(-1, 3) @ rot.T + np.array([self.ox, 0.0, self.oz])
            n = np.asarray(buf["n"]).reshape(-1, 3) @ rot.T
            label = f"{self.name}/{group}" if group else self.name
            mesh = self.g.mesh(
                label,
                p.ravel().tolist(),
                n.ravel().tolist(),
                buf["i"],
                material,
                uvs=buf["uv"],
                custom={"_WEATHER": buf["w"]},
            )
            # Every node names the part it belongs to (the kit), so the viewer can select it; a kit
            # with a `path` puts its parts under that branch of the inspection tree.
            extras = {"part": self.name, **(self.extras.get(group) or {})}
            if self.path and "path" not in extras:
                extras["path"] = [*self.path, extras["part"]]
            out.append((label, mesh, extras))
        self.buffers.clear()
        return out

    def emit(self) -> list[int]:
        """Write the merged meshes as scene nodes; returns their indices."""
        return [self.g.node(label, mesh, extras=extras) for label, mesh, extras in self.meshes()]
