"""KTX2 encoding through Khronos `toktx` (KTX-Software, Apache-2.0).

The binary is found through $TOKTX or PATH. Colour goes to ETC1S, data (normals, masks,
material weights) to UASTC with zstd, both with full mip chains, as the 3D standard asks.
"""

import os
import shutil
import subprocess
from pathlib import Path

MODES = {
    "color": ["--encode", "etc1s", "--clevel", "2", "--qlevel", "192", "--assign_oetf", "srgb"],
    "color-linear": ["--encode", "etc1s", "--clevel", "4", "--qlevel", "255", "--assign_oetf", "linear"],
    "data": ["--encode", "uastc", "--uastc_quality", "2", "--zcmp", "19", "--assign_oetf", "linear"],
}


def toktx() -> str:
    found = os.environ.get("TOKTX") or shutil.which("toktx")
    if not found:
        raise SystemExit("toktx not found: install KTX-Software and set $TOKTX or PATH")
    return found


def encode(sources: list[Path], target: Path, mode: str, size: tuple[int, int] | None = None) -> Path:
    """Encode one image, or several as the layers of an array texture, with mipmaps."""
    args = [toktx(), "--t2", "--genmipmap", *MODES[mode]]
    if os.environ.get("KTX_DRAFT"):  # quick, larger files while iterating on looks
        args += ["--clevel", "0", "--qlevel", "96"] if "etc1s" in args else ["--uastc_quality", "0", "--zcmp", "3"]
    if size:
        args += ["--resize", f"{size[0]}x{size[1]}"]
    if len(sources) > 1:
        args += ["--layers", str(len(sources))]
    target.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    lib = Path(args[0]).resolve().parent.parent / "lib"
    if lib.is_dir():  # the release tarball keeps libktx next to bin/
        env["LD_LIBRARY_PATH"] = f"{lib}:{env.get('LD_LIBRARY_PATH', '')}"
    subprocess.run([*args, str(target), *map(str, sources)], check=True, env=env, capture_output=True)
    return target
