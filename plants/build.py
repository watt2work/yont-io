"""Build the 3D assets of one plant site, end to end, the same way for every plant type.

    uv run --locked --group assets python -m plants.build --plant hes --site hes-a
    uv run --locked --group assets python -m plants.build --plant res --site res-a --draft
    uv run --locked --group assets python -m plants.build --plant hes --site hes-a --only scene,check

Steps, in order (each also runs on its own with --only):

1. library  CC0 ground textures packed into KTX2 arrays, graded to the plant's palette
            (plants.assets.terrain), and the structure surfaces shared by all plants
            (plants.assets.structures); sources from Poly Haven in --textures.
2. scene    real terrain from Copernicus DEM + OpenStreetMap, the structures placed on it,
            water, viewpoints, then the ground maps (splat/macro/normal) and the context and
            horizon rings (plants.<plant>.scene).
3. manifest what the viewer opens (/data/manifest.json).
4. meshopt  geometry compression of the scene (EXT_meshopt_compression + quantisation) with
            gltf-transform from plants/viewer/node_modules; about 4x smaller.
5. check    KTX2 validation, the scene extras the viewer needs, sizes.

--draft encodes the KTX2 textures fast at low quality (for iterating on looks); without it the
encodes are final. Arguments after `--` go to the plant's scene builder (e.g. --osm, --dem).
Needs toktx (KTX-Software; $TOKTX or PATH) and Node.js ($NODE, PATH, or the Windows install
when running under WSL).
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS = ("library", "scene", "manifest", "meshopt", "check")
TITLES = {"hes": "nehir tipi HES", "res": "rüzgar santrali", "jes": "jeotermal santral"}
EXTRAS = ("terrain", "rings", "viewpoints", "geo")  # what the viewer relies on in a real-site scene


def default_out(plant: str) -> Path:
    # The HES data folder predates the per-plant naming; keep it where the viewer expects it.
    return ROOT / ".local" / "plants" / ("viewer" if plant == "hes" else f"viewer-{plant}")


def _node() -> tuple[str, bool]:
    """Node.js executable and whether it is the Windows one (paths must then be converted)."""
    found = os.environ.get("NODE") or shutil.which("node")
    if found:
        return found, found.lower().endswith(".exe")
    windows = Path("/mnt/c/Program Files/nodejs/node.exe")
    if windows.exists():
        return str(windows), True
    raise SystemExit("node not found: install Node.js or set $NODE")


def _path_for(path: Path, windows: bool) -> str:
    if not windows:
        return str(path)
    return subprocess.run(
        ["wslpath", "-w", str(path)], check=True, capture_output=True, text=True
    ).stdout.strip()


def library(plant: str, out: Path, textures: Path) -> None:
    from .assets import structures, terrain

    terrain.main(["--source", str(textures), "--out", str(out / "library"), "--plant", plant])
    structures.main(["--source", str(textures), "--out", str(out / "library")])


def scene(plant: str, site: str, out: Path, extra: list[str]) -> None:
    importlib.import_module(f"plants.{plant}.scene").main(["--site", site, "--out", str(out), *extra])


def scenes(site: str, out: Path) -> dict[str, Path]:
    """The site's scenes in the data folder: `<site>-site.glb` and any others (`-powerhouse`)."""
    found = {p.stem.removeprefix(f"{site}-"): p for p in sorted(out.glob(f"{site}-*.glb"))}
    return {k: p for k, p in found.items() if "." not in k}  # not a half-written .meshopt.glb


def manifest(plant: str, site: str, out: Path) -> None:
    data = {
        "site": site,
        "title": f"{site} · {TITLES.get(plant, plant)}",
        "scenes": {"site": f"{site}-site.glb"} | {k: p.name for k, p in scenes(site, out).items()},
    }
    (out / "manifest.json").write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")


def meshopt(site: str, out: Path) -> None:
    node, windows = _node()
    cli = ROOT / "plants" / "viewer" / "node_modules" / "@gltf-transform" / "cli" / "bin" / "cli.js"
    if not cli.exists():
        raise SystemExit("gltf-transform missing: run `npm ci` in plants/viewer")
    for glb in scenes(site, out).values():
        _meshopt(glb, node, windows, cli)


def _meshopt(glb: Path, node: str, windows: bool, cli: Path) -> None:
    packed = glb.with_suffix(".meshopt.glb")
    subprocess.run(
        [
            node,
            _path_for(cli, windows),
            "meshopt",
            _path_for(glb, windows),
            _path_for(packed, windows),
            "--level",
            "medium",
            # 16-bit positions: on a 6.5 km terrain 14 bits step 0.4 m, which opens seams between
            # the terrain and the slabs and kerbs laid on it.
            "--quantize-position",
            "16",
        ],
        check=True,
    )
    before, after = glb.stat().st_size, packed.stat().st_size
    packed.replace(glb)
    print(f"  {glb.name}: {before / 1e6:.1f} MB -> {after / 1e6:.1f} MB")


def check(site: str, out: Path) -> None:
    from .core.gltf import read_glb
    from .core.ktx import toktx

    problems = []
    validator = Path(toktx()).with_name("ktx2check")
    textures = sorted(out.rglob("*.ktx2"))
    for path in textures:
        if (
            validator.exists()
            and subprocess.run([str(validator), "-q", str(path)], capture_output=True).returncode != 0
        ):
            problems.append(f"invalid KTX2: {path.relative_to(out)}")
    glb = out / f"{site}-site.glb"
    extras = read_glb(glb.read_bytes())["scenes"][0].get("extras", {})
    if "geo" in extras:  # a real site: everything the viewer builds the world from
        problems += [f"scene extras lack '{key}'" for key in EXTRAS if key not in extras]
    for entry in (extras.get("rings") or {}).values():
        problems += [
            f"missing ring file {entry[k]}"
            for k in ("heights", "colour", "normal")
            if not (out / entry[k]).exists()
        ]
    sizes = {
        p.relative_to(out).as_posix(): p.stat().st_size for p in [*scenes(site, out).values(), *textures]
    }
    total = sum(sizes.values())
    for name, size in sorted(sizes.items(), key=lambda kv: -kv[1])[:8]:
        print(f"  {size / 1e6:6.1f} MB  {name}")
    print(f"  {total / 1e6:6.1f} MB  scene + textures, {len(textures)} KTX2 files")
    if problems:
        raise SystemExit("check failed:\n  " + "\n  ".join(problems))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--plant", required=True, help="plant type: a package under plants/ with a scene module (hes, res, jes)"
    )
    parser.add_argument("--site", required=True, help="site preset of that plant, e.g. hes-a")
    parser.add_argument("--out", type=Path, help="data folder the viewer serves (default per plant)")
    parser.add_argument(
        "--textures", type=Path, default=Path.home() / "data" / "polyhaven", help="Poly Haven downloads"
    )
    parser.add_argument("--draft", action="store_true", help="fast, low-quality KTX2 encodes")
    parser.add_argument("--only", help=f"comma-separated subset of {','.join(STEPS)}")
    args, extra = parser.parse_known_args(argv)
    extra = [a for a in extra if a != "--"]
    out = args.out or default_out(args.plant)
    out.mkdir(parents=True, exist_ok=True)
    steps = STEPS if not args.only else tuple(s for s in STEPS if s in args.only.split(","))
    if args.draft:
        os.environ["KTX_DRAFT"] = "1"
    else:
        os.environ.pop("KTX_DRAFT", None)
    run = {
        "library": lambda: library(args.plant, out, args.textures.expanduser()),
        "scene": lambda: scene(args.plant, args.site, out, extra),
        "manifest": lambda: manifest(args.plant, args.site, out),
        "meshopt": lambda: meshopt(args.site, out),
        "check": lambda: check(args.site, out),
    }
    for step in steps:
        started = time.perf_counter()
        print(f"[{step}]", flush=True)
        run[step]()
        print(f"[{step}] {time.perf_counter() - started:.0f} s", flush=True)
    print(f"done: {out} (serve with: uv run --locked python -m plants.viewer.serve --data {out})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
