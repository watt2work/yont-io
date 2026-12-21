"""Self-contained GLBs of the RES scenes for yont.io (three.js WebGL, plain GLTFLoader).

The viewer's GLBs lean on its own runtime: a material names a library `surface` (KTX2 array
layers, UVs in metres) and the terrain draws from splat and macro maps. yont.io loads glTF with
three's stock GLTFLoader, so here those references become plain glTF:

- every library surface is embedded once as WebP textures (albedo, normal, ARM packed as
  occlusion-roughness-metalness), scaled to the surface's tile with KHR_texture_transform; the
  material's base colour, roughness and metalness factors multiply them exactly as the viewer
  does (minus its procedural grime and streaks);
- the near terrain gets UVs over its extent and the painted far-field colour (macro map);
- the context and horizon rings become meshes with their painted colour, so the ridge sits in
  its real landscape out to the horizon.

    uv run --group assets python -m plants.res.yont_io --viewer .local/plants/viewer-res \\
        --source ~/data/polyhaven --out web/public/plants/wind/ege
"""

import argparse
import io
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image

from ..assets.structures import NEUTRAL, SURFACES
from ..assets.terrain import _grade, _linear, _srgb

SURFACE_SIZE = 512  # px per repeat: 2-4 m tiles give 128-256 px/m
RING_SINK = 25.0  # m, as the viewer (plants/viewer/static/terrain.js)
MACRO_MAX = 4096  # px along the terrain's long side (~1.5 m/px on the RES ridge)


def _webp(image: Image.Image, quality: int = 86, lossless: bool = False) -> bytes:
    out = io.BytesIO()
    image.save(out, "WEBP", quality=quality, lossless=lossless, method=5)
    return out.getvalue()


def surface_images(source: Path, ids, size: int = SURFACE_SIZE) -> dict[str, dict[str, bytes]]:
    """WebP albedo, normal and ARM of each library surface, graded like the KTX2 library."""
    images = {}
    for surface in ids:
        asset, _tile, colour, _weathering = SURFACES[surface]
        folder = source / "textures" / asset
        maps = {}
        for kind in ("diff", "nor_gl", "arm"):
            image = Image.open(folder / f"{asset}_{kind}_2k.jpg").convert("RGB")
            image = image.resize((size, size), Image.Resampling.LANCZOS)
            if kind == "diff":
                linear = _linear(np.asarray(image, dtype=np.float64) / 255.0)
                average = linear.reshape(-1, 3).mean(axis=0)
                graded = _srgb(_grade(linear, average, colour or NEUTRAL))
                image = Image.fromarray(np.round(graded * 255).astype(np.uint8), "RGB")
            maps[kind] = _webp(image, quality=90 if kind == "nor_gl" else 86)
        images[surface] = maps
    return images


COATING_TILE = 1.5  # m per repeat of the generated factory coating


def _periodic_noise(rng: np.random.Generator, size: int, wavelength: float) -> np.ndarray:
    """Tileable band-limited noise, zero mean, unit deviation; `wavelength` in pixels."""
    f = np.fft.fftfreq(size)
    radius = np.hypot(*np.meshgrid(f, f, indexing="ij")) * wavelength
    spectrum = np.fft.fft2(rng.standard_normal((size, size))) * np.exp(-((radius - 1.0) ** 2) * 2.0)
    field = np.fft.ifft2(spectrum).real
    return (field - field.mean()) / field.std()


def coating_images(size: int = SURFACE_SIZE, seed: int = 7) -> dict[str, bytes]:
    """A new factory coating (wind turbine tower, GRP cover and blades): an even albedo averaging
    white, so the material colour is the finish's colour; a faint waviness in the normal map;
    roughness varying a few per cent. Generated here, no library image."""
    rng = np.random.default_rng(seed)
    cloud = _periodic_noise(rng, size, 180.0)
    albedo = np.clip(0.985 + 0.008 * cloud, 0.0, 1.0)
    peel = 0.6 * _periodic_noise(rng, size, 14.0) + 0.4 * _periodic_noise(rng, size, 6.0)  # ~40 and ~18 mm
    height = 0.02 * peel  # gentle waviness: orange peel itself is finer than a pixel
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / 2
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / 2
    normal = np.stack([-dx, dy, np.ones_like(dx)], axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    rough = np.clip(0.93 + 0.04 * cloud + 0.02 * peel, 0.0, 1.0)

    def rgb(a):
        return Image.fromarray(np.round(np.clip(a, 0, 1) * 255).astype(np.uint8), "RGB")

    diff = np.repeat(_srgb(albedo)[..., None], 3, axis=-1)
    arm = np.stack([np.ones_like(rough), rough, np.zeros_like(rough)], axis=-1)
    return {
        "diff": _webp(rgb(diff)),
        "nor_gl": _webp(rgb((normal + 1) / 2), quality=92),
        "arm": _webp(rgb(arm)),
    }


class Glb:
    """A GLB opened for appending images, meshes and nodes to its JSON and binary chunk."""

    def __init__(self, blob: bytes):
        magic, version, length = struct.unpack_from("<III", blob, 0)
        if magic != 0x46546C67 or version != 2 or length != len(blob):
            raise ValueError("not a glTF 2.0 binary")
        size = struct.unpack_from("<I", blob, 12)[0]
        self.doc = json.loads(blob[20 : 20 + size])
        offset = 20 + size
        bin_size, kind = struct.unpack_from("<II", blob, offset)
        if kind != 0x004E4942:
            raise ValueError("second chunk is not BIN")
        self.binary = bytearray(blob[offset + 8 : offset + 8 + bin_size])

    def view(self, data: bytes, target: int | None = None) -> int:
        self.binary += b"\0" * (-len(self.binary) % 4)
        view = {"buffer": 0, "byteOffset": len(self.binary), "byteLength": len(data)}
        if target:
            view["target"] = target
        self.binary += data
        self.doc.setdefault("bufferViews", []).append(view)
        return len(self.doc["bufferViews"]) - 1

    def accessor(self, array: np.ndarray, kind: str, target: int | None = None, bounds: bool = False) -> int:
        component = {np.float32: 5126, np.uint32: 5125, np.uint16: 5123}[array.dtype.type]
        accessor = {
            "bufferView": self.view(array.tobytes(), target),
            "componentType": component,
            "count": int(array.shape[0]),
            "type": kind,
        }
        if bounds:
            accessor["min"] = array.min(axis=0).tolist()
            accessor["max"] = array.max(axis=0).tolist()
        self.doc.setdefault("accessors", []).append(accessor)
        return len(self.doc["accessors"]) - 1

    def texture(self, webp: bytes, name: str, repeat: bool = True) -> int:
        images = self.doc.setdefault("images", [])
        images.append({"name": name, "mimeType": "image/webp", "bufferView": self.view(webp)})
        samplers = self.doc.setdefault("samplers", [])
        wrap = 10497 if repeat else 33071  # REPEAT / CLAMP_TO_EDGE
        sampler = {"magFilter": 9729, "minFilter": 9987, "wrapS": wrap, "wrapT": wrap}
        if sampler not in samplers:
            samplers.append(sampler)
        textures = self.doc.setdefault("textures", [])
        textures.append(
            {
                "sampler": samplers.index(sampler),
                "extensions": {"EXT_texture_webp": {"source": len(images) - 1}},
            }
        )
        self._use("EXT_texture_webp", required=True)
        return len(textures) - 1

    def _use(self, extension: str, required: bool = False) -> None:
        used = self.doc.setdefault("extensionsUsed", [])
        if extension not in used:
            used.append(extension)
        if required:
            needed = self.doc.setdefault("extensionsRequired", [])
            if extension not in needed:
                needed.append(extension)

    def ref(self, texture: int, scale: float | None = None, **extra) -> dict:
        info = {"index": texture, **extra}
        if scale is not None:
            info["extensions"] = {"KHR_texture_transform": {"scale": [scale, scale]}}
            self._use("KHR_texture_transform")
        return info

    def to_bytes(self) -> bytes:
        self.binary += b"\0" * (-len(self.binary) % 4)
        self.doc["buffers"] = [{"byteLength": len(self.binary)}]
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


def texture_surfaces(glb: Glb, images: dict[str, dict[str, bytes]], tiles: dict[str, float]) -> list[str]:
    """Give every material that names a library surface its embedded textures; returns the ids used."""
    used = sorted(
        {
            m["extras"]["surface"]
            for m in glb.doc["materials"]
            if (m.get("extras") or {}).get("surface") in images
        }
    )
    made = {}
    for surface in used:
        maps = images[surface]
        made[surface] = {
            kind: glb.texture(maps[kind], f"{surface}-{kind}") for kind in ("diff", "nor_gl", "arm")
        }
    for material in glb.doc["materials"]:
        surface = (material.get("extras") or {}).get("surface")
        if surface not in made:
            continue
        scale = 1.0 / tiles[surface]
        t = made[surface]
        pbr = material.setdefault("pbrMetallicRoughness", {})
        pbr["baseColorTexture"] = glb.ref(t["diff"], scale)
        pbr["metallicRoughnessTexture"] = glb.ref(t["arm"], scale)
        material["normalTexture"] = glb.ref(t["nor_gl"], scale)
        material["occlusionTexture"] = glb.ref(t["arm"], scale, strength=0.6)
    return used


def _terrain_node(doc: dict) -> dict | None:
    return next((n for n in doc["nodes"] if (n.get("extras") or {}).get("role") == "terrain"), None)


def texture_terrain(glb: Glb, macro: np.ndarray, extent) -> None:
    """UVs over the near terrain's extent and its painted far-field colour as the base colour."""
    node = _terrain_node(glb.doc)
    if node is None:
        return
    x0, z0, x1, z1 = extent
    for primitive in glb.doc["meshes"][node["mesh"]]["primitives"]:
        position = glb.doc["accessors"][primitive["attributes"]["POSITION"]]
        view = glb.doc["bufferViews"][position["bufferView"]]
        start = view.get("byteOffset", 0) + position.get("byteOffset", 0)
        raw = bytes(glb.binary[start : start + position["count"] * 12])
        xyz = np.frombuffer(raw, np.float32).reshape(-1, 3)
        uv = np.stack([(xyz[:, 0] - x0) / (x1 - x0), (xyz[:, 2] - z0) / (z1 - z0)], axis=1).astype(np.float32)
        primitive["attributes"]["TEXCOORD_0"] = glb.accessor(uv, "VEC2", 34962)
        material = glb.doc["materials"][primitive["material"]]
        colour = Image.fromarray(np.ascontiguousarray(macro[..., :3]), "RGB")
        material["pbrMetallicRoughness"]["baseColorTexture"] = glb.ref(
            glb.texture(_webp(colour, 88), "terrain-macro", repeat=False)
        )
        material.pop("extras", None)


def ring_mesh(
    glb: Glb, name: str, meta: dict, heights: np.ndarray, colour: Image.Image, datum: float
) -> None:
    """A ring of the far landscape as a plain mesh: its grid without the cells over the finer terrain."""
    rows, cols = heights.shape
    x0, z0, x1, z1 = meta["extent"]
    # Like the viewer: vertices over the finer terrain sink out of sight, and only cells with all
    # four corners there are dropped, so the ring's edge tucks under the near terrain.
    hx0, hz0, hx1, hz1 = meta["hole"]
    xs = np.linspace(x0, x1, cols, dtype=np.float64)
    zs = np.linspace(z0, z1, rows, dtype=np.float64)
    gx, gz = np.meshgrid(xs, zs)
    y = heights.astype(np.float64) * meta["scale"] + meta["offset"] - datum
    under = (gx > hx0) & (gx < hx1) & (gz > hz0) & (gz < hz1)
    shown = y.copy()
    y = np.where(under, y - RING_SINK, y)
    position = np.stack([gx, y, gz], axis=-1).reshape(-1, 3).astype(np.float32)
    uv = np.stack([(gx - x0) / (x1 - x0), (gz - z0) / (z1 - z0)], axis=-1).reshape(-1, 2).astype(np.float32)
    # Normals from the height grid.
    dy_dx = np.gradient(shown, xs, axis=1)
    dy_dz = np.gradient(shown, zs, axis=0)
    normal = np.stack([-dy_dx, np.ones_like(shown), -dy_dz], axis=-1)
    normal = (normal / np.linalg.norm(normal, axis=-1, keepdims=True)).reshape(-1, 3).astype(np.float32)
    r, c = np.meshgrid(np.arange(rows - 1), np.arange(cols - 1), indexing="ij")
    inside = under[r, c] & under[r, c + 1] & under[r + 1, c] & under[r + 1, c + 1]
    a = (r * cols + c)[~inside]
    b, d, e = a + 1, a + cols, a + cols + 1
    index = np.stack([a, d, b, b, d, e], axis=-1).reshape(-1).astype(np.uint32)
    material = {
        "name": f"{name}-ring",
        "pbrMetallicRoughness": {
            "baseColorFactor": [1, 1, 1, 1],
            "metallicFactor": 0.0,
            "roughnessFactor": 0.95,
            "baseColorTexture": glb.ref(glb.texture(_webp(colour, 84), f"{name}-colour", repeat=False)),
        },
    }
    glb.doc["materials"].append(material)
    glb.doc["meshes"].append(
        {
            "name": f"{name} ring",
            "primitives": [
                {
                    "attributes": {
                        "POSITION": glb.accessor(position, "VEC3", 34962, bounds=True),
                        "NORMAL": glb.accessor(normal, "VEC3", 34962),
                        "TEXCOORD_0": glb.accessor(uv, "VEC2", 34962),
                    },
                    "indices": glb.accessor(index, "SCALAR", 34963),
                    "material": len(glb.doc["materials"]) - 1,
                }
            ],
        }
    )
    glb.doc["nodes"].append(
        {"name": f"{name} ring", "mesh": len(glb.doc["meshes"]) - 1, "extras": {"role": "ring"}}
    )
    glb.doc["scenes"][0]["nodes"].append(len(glb.doc["nodes"]) - 1)


def single_turbine(glb: Glb) -> bytes:
    """WTG-1 alone (tower, nacelle, rotor) at the origin, tower foot at y 0, for Atlas to instance.

    Unused meshes and data stay in the binary chunk: prune the file afterwards (gltf-transform).
    """
    import copy

    doc = copy.deepcopy(glb.doc)
    index = next(i for i, n in enumerate(doc["nodes"]) if n.get("name") == "WTG-1")
    doc["nodes"][index]["translation"] = [0.0, 0.0, 0.0]
    doc["scenes"] = [
        {"nodes": [index], "extras": {"source": "plants/res/turbine.py (V90-2.0)", "axes": "rotor faces +x"}}
    ]
    single = Glb.__new__(Glb)
    single.doc, single.binary = doc, bytearray(glb.binary)
    return single.to_bytes()


def export(
    viewer: Path, source: Path, out: Path, site: str = "res-a", macro: np.ndarray | None = None
) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((viewer / "manifest.json").read_text())
    library = json.loads((viewer / "library" / "structures.json").read_text())
    tiles = {s["id"]: s["tile"] for s in library["surfaces"]}
    images = surface_images(source, tiles)
    images["coating"] = coating_images()  # the turbine's own finish (plants/res/turbine.py)
    tiles["coating"] = COATING_TILE
    written = {}
    for scene, entry in manifest["scenes"].items():
        path = viewer / (entry if isinstance(entry, str) else entry["file"])
        glb = Glb(path.read_bytes())
        used = texture_surfaces(glb, images, tiles)
        extras = glb.doc["scenes"][0].get("extras", {})
        if scene == "site":
            target = out / "turbine.glb"
            target.write_bytes(single_turbine(glb))
            written["turbine"] = {"file": target.name, "bytes": target.stat().st_size, "surfaces": used}
        if "terrain" in extras and macro is not None:
            texture_terrain(glb, macro, extras["terrain"]["extent"])
        for name, meta in (extras.get("rings") or {}).items():
            cols, rows = meta["size"]
            heights = np.fromfile(viewer / meta["heights"], dtype="<u2").reshape(rows, cols)
            preview = viewer / Path(meta["heights"]).with_name(f"preview-{name}.png")
            ring_mesh(glb, name, meta, heights, Image.open(preview).convert("RGB"), float(extras["datum"]))
        # yont.io draws its own sky and terrain: drop the viewer's external map references.
        for key in ("terrain", "rings", "structures"):
            extras.pop(key, None)
        target = out / f"{scene}.glb"
        target.write_bytes(glb.to_bytes())
        written[scene] = {"file": target.name, "bytes": target.stat().st_size, "surfaces": used}
    (out / "LICENSES.json").write_text(
        json.dumps(
            [
                {
                    "file": f"textures/{SURFACES[s][0]}",
                    "url": f"https://polyhaven.com/a/{SURFACES[s][0]}",
                    "license": "CC0-1.0",
                    "author": "Poly Haven",
                    "changes": "resized, colour graded, embedded as WebP",
                }
                for s in sorted({s for w in written.values() for s in w["surfaces"]})
                if s in SURFACES  # the generated coating has no source image
            ],
            indent=2,
        )
        + "\n"
    )
    return written


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--viewer", type=Path, required=True, help="the viewer build (manifest.json, GLBs, library)"
    )
    parser.add_argument("--source", type=Path, required=True, help="Poly Haven textures")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--macro", type=Path, help="far-field colour (PNG) to drape on the near terrain")
    args = parser.parse_args(argv)
    macro = np.asarray(Image.open(args.macro).convert("RGB")) if args.macro else None
    written = export(args.viewer, args.source.expanduser(), args.out, macro=macro)
    print(json.dumps(written, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
