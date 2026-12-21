"""Structure material library: CC0 surfaces (concrete, plaster, sheet, steel) as KTX2 array textures.

    uv run --group assets python -m plants.assets.structures --source ~/data/polyhaven --out DIR

Shared by every plant type. Scenes built with `plants.core.kit` name a surface per material
(glTF material extras `surface`) and carry UVs in metres; the viewer divides them by the
surface's `tile` and multiplies the colour by the material's base colour, so one painted-steel
layer serves the blue penstock, the grey door and the green transformer alike. Surfaces that are
painted on site (`paint: true`) are graded to a neutral grey for that reason; the others keep
their own, art-directed colour. `weathering` scales the viewer's grime, streaks and water line.
"""

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from ..core.ktx import encode
from .terrain import _grade, _linear, _srgb

NEUTRAL = (0.62, 0.62, 0.62)  # linear mean of the paint layers: tints up to ~1.6x stay below white
# id -> Poly Haven asset, metres per repeat, linear mean colour (or None: neutral, tinted in the scene), weathering
SURFACES = {
    "formed_concrete": ("concrete_wall_008", 2.4, (0.36, 0.36, 0.345), 1.0),  # architectural, tie holes
    "board_concrete": ("concrete_layers_02", 3.0, (0.30, 0.30, 0.29), 1.0),  # board-formed hydraulic concrete
    "slab": ("concrete_floor_02", 4.0, (0.27, 0.27, 0.26), 0.5),  # floors, aprons, paving
    "plaster": ("painted_plaster_wall", 3.0, None, 0.8),  # rendered and painted walls
    "sheet": ("corrugated_iron_02", 2.0, None, 0.5),  # roof and cladding, ribs along v
    "tread": ("metal_plate", 1.2, (0.30, 0.30, 0.30), 0.3),  # chequer plate: stairs, covers
    "paint": ("blue_metal_plate", 2.0, None, 0.4),  # painted steel
    "rust": ("rusty_metal_02", 2.0, (0.30, 0.20, 0.14), 0.0),  # bare, weathered steel
}
SIZE = 1024  # 2.4-4 m per repeat gives 250-430 px/m, the standard's 256 px/m for structures
NOISE = 256  # tileable weathering noise, read by the viewer instead of computing noise per pixel


def noise(size: int = NOISE, seed: int = 7) -> np.ndarray:
    """Four tileable noise channels in 0..1 (RGBA): broad patches, ragged edges, streaks, fine.

    White noise filtered in the frequency domain is periodic by construction, so the texture
    repeats without seams; each channel keeps a different band of frequencies.
    """
    rng = np.random.default_rng(seed)
    f = np.fft.fftfreq(size)
    radius = np.hypot(*np.meshgrid(f, f, indexing="ij")) * size  # cycles per tile
    channels = []
    for low, high in ((1.0, 4.0), (3.0, 14.0), (6.0, 40.0), (20.0, 90.0)):
        band = np.exp(-0.5 * (radius / high) ** 2) * (1.0 - np.exp(-0.5 * (radius / low) ** 2))
        field = np.real(np.fft.ifft2(np.fft.fft2(rng.standard_normal((size, size))) * band))
        field = (field - field.mean()) / (field.std() + 1e-9)
        channels.append(np.clip(0.5 + 0.18 * field, 0.0, 1.0))
    return np.stack(channels, axis=-1)


def build(source: Path, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    surfaces, register = [], []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        layers = {"diff": [], "nor_gl": [], "arm": []}
        for layer, (surface, (asset, tile, colour, weathering)) in enumerate(SURFACES.items()):
            folder = source / "textures" / asset
            for kind, files in layers.items():
                image = (
                    Image.open(folder / f"{asset}_{kind}_2k.jpg")
                    .convert("RGB")
                    .resize((SIZE, SIZE), Image.Resampling.LANCZOS)
                )
                if kind == "diff":
                    linear = _linear(np.asarray(image, dtype=np.float64) / 255.0)
                    average = linear.reshape(-1, 3).mean(axis=0)
                    image = Image.fromarray(
                        np.round(_srgb(_grade(linear, average, colour or NEUTRAL)) * 255).astype(np.uint8),
                        "RGB",
                    )
                path = tmp / f"{surface}_{kind}.png"
                image.save(path)
                files.append(path)
            surfaces.append(
                {
                    "id": surface,
                    "layer": layer,
                    "source": asset,
                    "tile": tile,
                    "paint": colour is None,
                    "average": list(colour or NEUTRAL),
                    "weathering": weathering,
                }
            )
            register.append(
                {
                    "file": f"textures/{asset}",
                    "url": f"https://polyhaven.com/a/{asset}",
                    "license": "CC0-1.0",
                    "author": "Poly Haven",
                    "changes": "resized, colour graded, packed into KTX2 array layers",
                }
            )
        encode(layers["diff"], out / "structures-albedo.ktx2", "color")
        encode(layers["nor_gl"], out / "structures-normal.ktx2", "data")
        encode(layers["arm"], out / "structures-arm.ktx2", "color-linear")
        path = tmp / "noise.png"
        Image.fromarray(np.round(noise() * 255).astype(np.uint8), "RGBA").save(path)
        encode([path], out / "structures-noise.ktx2", "data")
    library = {
        "albedo": "structures-albedo.ktx2",
        "normal": "structures-normal.ktx2",
        "arm": "structures-arm.ktx2",
        "noise": "structures-noise.ktx2",
        "normal_convention": "OpenGL (+Y up in tangent space)",
        "uv": "metres; divide by the surface's tile",
        "surfaces": surfaces,
    }
    (out / "structures.json").write_text(json.dumps(library, indent=2) + "\n")
    _register(out / "LICENSES.json", register)
    return library


def _register(path: Path, entries: list[dict]) -> None:
    """Add entries to the library's licence register (shared with the terrain library), once each."""
    known = json.loads(path.read_text()) if path.exists() else []
    files = {entry["file"] for entry in known}
    path.write_text(
        json.dumps(known + [e for e in entries if e["file"] not in files], indent=2, ensure_ascii=False)
        + "\n"
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    library = build(args.source.expanduser(), args.out)
    print(json.dumps({"surfaces": [s["id"] for s in library["surfaces"]]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
