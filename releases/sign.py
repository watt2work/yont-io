"""Create a detached Ed25519 signature and a transport envelope for a yont.io manifest."""

import argparse
import base64
import json
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from yont_io.extensions import ReleaseManifest, release_digest, signed_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--private-key", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--instance-id")
    parser.add_argument("--site-id")
    parser.add_argument("--release-id")
    args = parser.parse_args()

    draft = json.loads(args.manifest.read_text())
    for key in ("instance_id", "site_id", "release_id"):
        if getattr(args, key):
            draft[key] = getattr(args, key)
    manifest = ReleaseManifest.model_validate(draft)
    key = load_pem_private_key(args.private_key.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        parser.error("yont.io release keys must be Ed25519.")
    signature = base64.b64encode(key.sign(signed_bytes(manifest))).decode()
    package = {"manifest": manifest.model_dump(mode="json"), "signature": signature}
    args.output.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n")
    print(release_digest(manifest))


if __name__ == "__main__":
    main()
