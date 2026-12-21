"""Terrain material library: CC0 ground textures packed as KTX2 array textures.

    uv run --group assets python -m plants.assets.terrain --source ~/data/polyhaven --out DIR [--plant res]

Sources are the Poly Haven downloads (CC0), kept outside the repository; only the packed
library is served. Layer order follows the plant's terrain `GROUND` (`plants.hes.terrain`,
`plants.res.terrain` with --plant res, `plants.jes.terrain` with --plant jes), so the scene's splat channels index the arrays
directly. Every source is written to the licence register.
"""

import argparse
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from ..core.ktx import encode
from ..hes.terrain import GROUND, GROUND_COLOUR

# ground id -> (Poly Haven asset, metres covered by one texture repeat)
SOURCES = {
    "forest_floor": ("aerial_grass_rock", 10.0),  # read as canopy from above; tinted by the far map
    "meadow": ("sparse_grass", 2.5),
    "mossy_rock": ("mossy_rock", 4.0),
    "bare_rock": ("dry_riverbed_rock", 6.0),  # layered rock: reads as a cliff when projected sideways
    "river_bed": ("river_small_rocks", 2.5),
    "gravel": ("gravel_road", 3.0),
    "cut_soil": ("brown_mud_rocks_01", 3.0),
    "bank": ("rock_ground", 4.0),
}
SKY = "kloofendal_48d_partly_cloudy_puresky"
ALBEDO_SIZE, DATA_SIZE = 2048, 1024


def plant_library(plant: str):
    """Ground ids, art-directed colours, sources, sky and roughness (or None) of a plant's library."""
    if plant == "res":
        from ..res import terrain as res

        return res.GROUND, res.GROUND_COLOUR, res.SOURCES, res.SKY, res.ROUGHNESS
    if plant == "jes":
        from ..jes import terrain as jes

        return jes.GROUND, jes.GROUND_COLOUR, jes.SOURCES, jes.SKY, jes.ROUGHNESS
    return GROUND, GROUND_COLOUR, SOURCES, SKY, None


def _linear(srgb: np.ndarray) -> np.ndarray:
    return np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)


def _srgb(linear: np.ndarray) -> np.ndarray:
    linear = np.clip(linear, 0.0, 1.0)
    return np.where(linear <= 0.0031308, 12.92 * linear, 1.055 * np.power(linear, 1 / 2.4) - 0.055)


def _grade(linear: np.ndarray, average: np.ndarray, target) -> np.ndarray:
    """Move a texture's mean colour to `target` without blowing up its hue variation.

    Brightness keeps its full detail; each pixel's hue may differ from the mean hue by at
    most +-30 % per channel and only half of that difference is kept. A plain per-channel
    gain would multiply a weak channel (the blue of a yellow rock, ~10x) and turn its
    bluish pixels purple.
    """
    weights = np.asarray([0.2126, 0.7152, 0.0722])
    lum = np.maximum(linear @ weights, 1e-5)[..., None]
    mean_lum = max(float(average @ weights), 1e-5)
    hue = linear / lum  # colour at unit luminance
    mean_hue = np.maximum(average / mean_lum, 1e-4)
    shift = np.clip(hue / mean_hue, 0.7, 1.3)
    return np.asarray(target) * (lum / mean_lum) * (1 + 0.5 * (shift - 1))


def build(source: Path, out: Path, plant: str = "hes") -> dict:
    ground_ids, colours, sources, sky_id, roughness = plant_library(plant)
    out.mkdir(parents=True, exist_ok=True)
    register, materials = [], []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        layers = {"diff": [], "nor_gl": [], "arm": []}
        for ground in ground_ids:
            asset, tile = sources[ground]
            folder = source / "textures" / asset
            for kind, files in layers.items():
                image = Image.open(folder / f"{asset}_{kind}_2k.jpg").convert("RGB")
                size = ALBEDO_SIZE if kind == "diff" else DATA_SIZE
                if image.size != (size, size):
                    image = image.resize((size, size), Image.Resampling.LANCZOS)
                if kind == "diff":
                    # Grade to the art-directed mean colour, so all eight sit in one valley.
                    linear = _linear(np.asarray(image, dtype=np.float64) / 255.0)
                    average = linear.reshape(-1, 3).mean(axis=0)
                    image = Image.fromarray(np.round(_srgb(_grade(linear, average, colours[ground])) * 255).astype(np.uint8), "RGB")
                path = tmp / f"{ground}_{kind}.png"
                image.save(path)
                files.append(path)
            materials.append({"id": ground, "source": asset, "tile": tile, "average": list(colours[ground]),
                              "graded_from": [round(v, 4) for v in average]})
            if roughness:
                materials[-1]["roughness"] = roughness[ground]
            register.append({"file": f"textures/{asset}", "url": f"https://polyhaven.com/a/{asset}", "license": "CC0-1.0",
                             "author": "Poly Haven", "changes": "resized, colour graded to the valley palette, packed into KTX2 array layers"})
        encode(layers["diff"], out / "terrain-albedo.ktx2", "color")
        encode(layers["nor_gl"], out / "terrain-normal.ktx2", "data")
        encode(layers["arm"], out / "terrain-arm.ktx2", "color-linear")
    sky = next((source / "hdri").glob(f"{sky_id}_*.hdr"))
    shutil.copyfile(sky, out / "sky.hdr")
    register.append({"file": f"hdri/{sky.name}", "url": f"https://polyhaven.com/a/{sky_id}", "license": "CC0-1.0",
                     "author": "Poly Haven", "changes": "none"})
    library = {
        "albedo": "terrain-albedo.ktx2",
        "normal": "terrain-normal.ktx2",
        "arm": "terrain-arm.ktx2",
        "normal_convention": "OpenGL (+Y up in tangent space)",
        "materials": materials,
        "sky": "sky.hdr",
    }
    (out / "terrain.json").write_text(json.dumps(library, indent=2) + "\n")
    (out / "LICENSES.json").write_text(json.dumps(register, indent=2, ensure_ascii=False) + "\n")
    return library


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--plant", choices=("hes", "res", "jes"), default="hes", help="whose ground set to pack")
    args = parser.parse_args(argv)
    library = build(args.source.expanduser(), args.out, args.plant)
    sizes = {p.name: p.stat().st_size for p in args.out.iterdir()}
    print(json.dumps({"materials": [m["id"] for m in library["materials"]], "bytes": sizes}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
