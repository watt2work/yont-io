"""Verify the offline signature with an independently trusted key, then verify every file and OCI blob."""

import argparse
import hashlib
import json
import re
import subprocess
import tarfile
from pathlib import Path, PurePosixPath

CONTROL = {"manifest.json", "manifest.sigstore.json"}


def sha_stream(file):
    state = hashlib.sha256()
    for chunk in iter(lambda: file.read(4 * 1024**2), b""):
        state.update(chunk)
    return state.hexdigest()


def sha(path):
    with path.open("rb") as file:
        return sha_stream(file)


def relative(path):
    p = PurePosixPath(path)
    if (
        p.is_absolute()
        or not p.parts
        or any(piece in ("", ".", "..") for piece in p.parts)
        or str(p) != path
        or "\\" in path
    ):
        raise ValueError("Unsafe package member path: " + path)
    return path


def inventory(root):
    files = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError("Unexpected symbolic link: " + rel)
        if path.is_dir() or rel in CONTROL:
            continue
        if not path.is_file():
            raise ValueError("Unexpected non-file member: " + rel)
        files.append({"path": relative(rel), "bytes": path.stat().st_size, "sha256": sha(path)})
    return files


def verify_oci(path):
    observed = {}
    indexes = {}
    with tarfile.open(path, "r:*") as archive:
        for member in archive:
            if member.isdir():
                continue
            if not member.isfile():
                raise ValueError("Unexpected OCI archive member type")
            name = relative(member.name)
            f = archive.extractfile(member)
            if name in ("oci-layout", "index.json"):
                indexes[name] = json.load(f)
            elif name.startswith("blobs/sha256/"):
                digest = name.split("/")[-1]
                if not re.fullmatch("[0-9a-f]{64}", digest) or sha_stream(f) != digest:
                    raise ValueError("Internal OCI layer digest mismatch")
                if digest in observed:
                    raise ValueError("Duplicate OCI blob")
                observed[digest] = member.size
        if indexes.get("oci-layout", {}).get("imageLayoutVersion") != "1.0.0":
            raise ValueError("Missing OCI layout")
        roots = indexes["index.json"].get("manifests", [])
        if not roots:
            raise ValueError("Empty image index")
        runnable = False
        pending = list(roots)
        visited = set()
        while pending:
            item = pending.pop()
            digest = item["digest"].removeprefix("sha256:")
            if observed.get(digest) != item["size"]:
                raise ValueError("Unresolved OCI descriptor")
            if digest in visited:
                continue
            visited.add(digest)
            if "manifest" in item["mediaType"] or "image.index" in item["mediaType"]:
                payload = json.load(archive.extractfile("blobs/sha256/" + digest))
                pending.extend(payload.get("manifests", []))
                pending.extend(payload.get("layers", []))
                if "config" in payload:
                    pending.append(payload["config"])
                    config_digest = payload["config"]["digest"].removeprefix("sha256:")
                    if config_digest not in observed:
                        raise ValueError("Unresolved OCI image configuration")
                    config = json.load(archive.extractfile("blobs/sha256/" + config_digest))
                    if payload.get("layers") and (config.get("os"), config.get("architecture")) == (
                        "linux",
                        "arm64",
                    ):
                        runnable = True
        if not runnable:
            raise ValueError("Image index has no runnable Linux arm64 manifest")
    return len(observed)


def verify(root, cosign, pub, trust, deep=True):
    root = root.resolve(strict=True)
    manifest = root / "manifest.json"
    bundle = root / "manifest.sigstore.json"
    subprocess.run(
        [
            str(cosign),
            "verify-blob",
            "--key",
            str(pub),
            "--bundle",
            str(bundle),
            "--trusted-root",
            str(trust),
            "--insecure-ignore-tlog",
            "--insecure-ignore-sct",
            str(manifest),
        ],
        check=True,
        capture_output=True,
    )
    record = json.loads(manifest.read_text())
    expected = record["files"]
    if len(expected) != len({relative(p["path"]) for p in expected}):
        raise ValueError("Duplicate manifest paths")
    found = inventory(root)
    if found != expected:
        raise ValueError("Package file list, size or SHA-256 differs from signed manifest")
    count = 0
    if deep:
        for item in found:
            if item["path"].endswith(".oci.tar"):
                count += verify_oci(root / item["path"])
    return {
        "release_id": record["release_id"],
        "source_sha": record["source_sha"],
        "manifest_sha256": sha(manifest),
        "signature": "verified using separately supplied public key",
        "signer_sha256": sha(pub),
        "files": len(found),
        "bytes": sum(f["bytes"] for f in found),
        "oci_blobs_verified": count,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--cosign", required=True, type=Path)
    parser.add_argument("--public-key", required=True, type=Path)
    parser.add_argument("--trusted-root", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.root, args.cosign, args.public_key, args.trusted_root), indent=2))
