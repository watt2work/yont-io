"""Self-contained GLB of the JES site for yont.io (three.js WebGL, plain GLTFLoader).

The same conversion as the RES scenes (plants/res/yont_io.py): every library surface is embedded as
WebP textures, the near terrain gets its painted macro colour, and the context and horizon rings
become plain meshes. The input is the viewer's site GLB without meshopt or quantisation:

    cd plants/viewer && npx gltf-transform dequantize ../../.local/plants/viewer-jes/jes-site.glb /tmp/site-raw.glb
    ktx extract --transcode rgba8 .local/plants/viewer-jes/jes-terrain/macro.ktx2 /tmp/macro.png
    uv run --group assets python -m plants.jes.yont_io --site-glb /tmp/site-raw.glb \\
        --viewer .local/plants/viewer-jes --source ~/data/polyhaven --macro /tmp/macro.png \\
        --out /tmp/gediz
    cd plants/viewer && npx gltf-transform meshopt /tmp/gediz/site.glb ../../web/public/plants/geothermal/gediz/site.glb
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from ..assets.structures import SURFACES
from ..res.yont_io import Glb, ring_mesh, surface_images, texture_surfaces, texture_terrain


def bake_terrain_transform(glb: Glb) -> None:
    """Move the terrain node's scale and offset into its vertices.

    `gltf-transform dequantize` turns the positions back into floats but leaves meshopt's
    quantisation as a node scale and translation, while the terrain UVs are computed from the
    vertices in scene metres.
    """
    node = next((n for n in glb.doc["nodes"] if (n.get("extras") or {}).get("role") == "terrain"), None)
    if node is None or ("scale" not in node and "translation" not in node):
        return
    if "rotation" in node or "matrix" in node:
        raise ValueError("terrain node is rotated")
    scale = np.asarray(node.pop("scale", [1.0, 1.0, 1.0]), np.float64)
    offset = np.asarray(node.pop("translation", [0.0, 0.0, 0.0]), np.float64)
    if not np.allclose(scale, scale[0]):
        raise ValueError("terrain node is scaled unevenly")
    for primitive in glb.doc["meshes"][node["mesh"]]["primitives"]:
        accessor = glb.doc["accessors"][primitive["attributes"]["POSITION"]]
        if accessor["componentType"] != 5126:
            raise ValueError("terrain positions are not floats")
        view = glb.doc["bufferViews"][accessor["bufferView"]]
        stride, count = view.get("byteStride", 12), accessor["count"]
        start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        raw = bytes(glb.binary[start : start + stride * (count - 1) + 12])
        xyz = np.ndarray((count, 3), np.float32, raw, 0, (stride, 4)).astype(np.float64) * scale + offset
        # A tightly packed copy (the dequantised file interleaves position and normal), which
        # texture_terrain reads as such.
        primitive["attributes"]["POSITION"] = glb.accessor(xyz.astype(np.float32), "VEC3", 34962, bounds=True)


def export(site_glb: Path, viewer: Path, source: Path, out: Path, macro: np.ndarray | None = None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    library = json.loads((viewer / "library" / "structures.json").read_text())
    tiles = {s["id"]: s["tile"] for s in library["surfaces"]}
    glb = Glb(site_glb.read_bytes())
    used = texture_surfaces(glb, surface_images(source, tiles), tiles)
    extras = glb.doc["scenes"][0].get("extras", {})
    if "terrain" in extras and macro is not None:
        bake_terrain_transform(glb)
        texture_terrain(glb, macro, extras["terrain"]["extent"])
    for name, meta in (extras.get("rings") or {}).items():
        cols, rows = meta["size"]
        heights = np.fromfile(viewer / meta["heights"], dtype="<u2").reshape(rows, cols)
        preview = viewer / Path(meta["heights"]).with_name(f"preview-{name}.png")
        ring_mesh(glb, name, meta, heights, Image.open(preview).convert("RGB"), float(extras["datum"]))
    # yont.io draws its own sky and terrain material: drop the viewer's external map references.
    for key in ("terrain", "rings", "structures"):
        extras.pop(key, None)
    target = out / "site.glb"
    target.write_bytes(glb.to_bytes())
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
                for s in used
            ],
            indent=2,
        )
        + "\n"
    )
    return {"file": target.name, "bytes": target.stat().st_size, "surfaces": used}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--site-glb", type=Path, required=True, help="the viewer's site GLB, dequantised")
    parser.add_argument(
        "--viewer", type=Path, required=True, help="the viewer build (library, terrain rings)"
    )
    parser.add_argument("--source", type=Path, required=True, help="Poly Haven textures")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--macro", type=Path, help="the near terrain's painted colour (PNG)")
    args = parser.parse_args(argv)
    macro = np.asarray(Image.open(args.macro).convert("RGB")) if args.macro else None
    print(json.dumps(export(args.site_glb, args.viewer, args.source.expanduser(), args.out, macro), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
