"""Materialise a pinned local snapshot from matching files or verified HF downloads."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.request import urlopen

PINS = {
    "qwen35": ("Qwen/Qwen3.5-4B", "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a", None),
    "qwen4": ("Qwen/Qwen4-35B-A3B", "e45bb9529f2e6c3f4c2c91984926a3e1619f296d", None),
    "qwen4-mac": ("unsloth/Qwen4-35B-A3B-GGUF", "85a51187d937d87d799be9a10fa30732ee31432c", "UD-IQ4_XS/"),
    "gemma": ("google/gemma-4-E4B-it", "4ecc2ba63bcac23ba4a767fc87025b1450f84c9c", None),
}


def verification(path, entry):
    if not path.is_file() or path.stat().st_size != entry["size"]:
        return None
    with path.open("rb") as f:
        h = hashlib.file_digest(f, "sha256").hexdigest()
        if entry.get("lfs"):
            return h if h == entry["lfs"]["sha256"] else None
        f.seek(0)
        git_hash = hashlib.sha1(b"blob " + str(entry["size"]).encode() + b"\0" + f.read()).hexdigest()
        return h if git_hash == entry["blobId"] else None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("model", choices=PINS)
    p.add_argument("destination", type=Path)
    p.add_argument("--source", action="append", type=Path, default=[])
    p.add_argument("--metadata-only", action="store_true")
    a = p.parse_args()
    repo, rev, prefix = PINS[a.model]
    with urlopen(f"https://huggingface.co/api/models/{repo}/revision/{rev}?blobs=true", timeout=45) as r:
        meta = json.load(r)
    if meta["sha"] != rev or meta["cardData"]["license"] != "apache-2.0":
        raise ValueError("Unexpected model identity or license")
    a.destination.mkdir(parents=True, exist_ok=True)
    manifest = {"publisher": repo, "revision": rev, "license": "apache-2.0", "files": {}}
    for entry in meta["siblings"]:
        file = entry["rfilename"]
        if prefix:
            if not file.startswith(prefix) or not file.endswith(".gguf"):
                continue
        elif "/" in file or not re.fullmatch(r"[\w.-]+\.(safetensors|json|jinja|txt|model)|LICENSE", file):
            continue
        if a.metadata_only and file.endswith((".gguf", ".safetensors")):
            continue
        name = Path(file).name
        dest = a.destination / name
        prior = verification(dest, entry)
        if prior is None and dest.exists():
            raise ValueError(f"Conflicting existing file: {dest}")
        if prior is None:
            for src in a.source:
                candidates = sorted(src.glob("*" + name))
                if name.endswith((".safetensors", ".gguf")):
                    # The shared flat library can give an identical shard a different name.
                    candidates += sorted(
                        p
                        for p in src.glob("*" + Path(name).suffix)
                        if p not in candidates and p.stat().st_size == entry["size"]
                    )
                for candidate in candidates:
                    prior = verification(candidate, entry)
                    if prior:
                        dest.symlink_to(candidate.resolve())
                        break
                if prior:
                    break
        if prior is None:
            with tempfile.NamedTemporaryFile(dir=a.destination, prefix=".partial-", delete=False) as f:
                tmp = Path(f.name)
            try:
                subprocess.run(
                    [
                        "curl",
                        "--proto",
                        "=https",
                        "--proto-redir",
                        "=https",
                        "--fail",
                        "--silent",
                        "--show-error",
                        "--retry",
                        "4",
                        "--location",
                        "--output",
                        str(tmp),
                        f"https://huggingface.co/{repo}/resolve/{rev}/{file}",
                    ],
                    check=True,
                )
                prior = verification(tmp, entry)
                if not prior:
                    raise ValueError(f"Publisher digest mismatch: {file}")
                os.replace(tmp, dest)
            finally:
                tmp.unlink(missing_ok=True)
        manifest["files"][name] = {"bytes": entry["size"], "sha256": prior}
        print(name, "verified", flush=True)
    if not manifest["files"]:
        raise ValueError("Empty snapshot")
    (a.destination / "source-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
