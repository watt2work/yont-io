import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "distribution"))
from import_oci import override  # noqa: E402
from verify import inventory, verify, verify_oci  # noqa: E402


@pytest.mark.parametrize("name", ["LICENSE", "NOTICE"])
def test_portal_includes_project_notice(name):
    public_copy = ROOT / "web/public/licenses" / f"yont-io-{name}.txt"
    assert public_copy.read_bytes() == (ROOT / name).read_bytes()


def test_signed_files_and_tamper_detection(tmp_path):
    tools = ROOT / ".local/tools"
    trust = ROOT / ".local/release-probe"
    if not (tools / "cosign").exists() or not (trust / "cosign.key").exists():
        pytest.skip("Local release validation signer and Cosign fixture required")
    root = tmp_path / "bundle"
    root.mkdir()
    (root / "payload").write_bytes(b"evidence")
    manifest = {"release_id": "test", "source_sha": "f" * 40, "files": inventory(root)}
    (root / "manifest.json").write_text(json.dumps(manifest))
    env = {**os.environ, "COSIGN_PASSWORD": (trust / "signing.password").read_text().strip()}
    subprocess.run(
        [
            str(tools / "cosign"),
            "sign-blob",
            "--key",
            str(trust / "cosign.key"),
            "--signing-config",
            str(trust / "sigstore.json"),
            "--bundle",
            str(root / "manifest.sigstore.json"),
            "--yes",
            str(root / "manifest.json"),
        ],
        check=True,
        env=env,
        capture_output=True,
    )

    def check():
        return verify(root, tools / "cosign", trust / "cosign.pub", trust / "root.json")

    assert check()["files"] == 1
    (root / "payload").write_bytes(b"altered")
    with pytest.raises(ValueError):
        check()
    (root / "payload").write_bytes(b"evidence")
    (root / "extra").write_bytes(b"unlisted")
    with pytest.raises(ValueError):
        check()
    (root / "extra").unlink()
    (root / "manifest.json").write_text(json.dumps({**manifest, "source_sha": "1" * 40}))
    with pytest.raises(subprocess.CalledProcessError):
        check()


def test_oci_internal_digest_and_composition(tmp_path):
    import hashlib

    archive = tmp_path / "image.tar"
    data = b"example layer"

    def descriptor(data, kind):
        return {
            "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
            "size": len(data),
            "mediaType": "application/vnd.oci.image." + kind,
        }

    config = b'{"os":"linux","architecture":"arm64"}'
    config_desc = descriptor(config, "config.v1+json")
    layer_desc = descriptor(data, "layer.v1.tar")
    manifest = json.dumps({"schemaVersion": 2, "config": config_desc, "layers": [layer_desc]}).encode()
    manifest_desc = descriptor(manifest, "manifest.v1+json")

    def make(content):
        with tarfile.open(archive, "w") as f:
            members = [
                ("oci-layout", b'{"imageLayoutVersion":"1.0.0"}'),
                ("index.json", json.dumps({"manifests": [manifest_desc]}).encode()),
            ]
            for desc, raw in ((config_desc, config), (layer_desc, content), (manifest_desc, manifest)):
                members.append(("blobs/sha256/" + desc["digest"].split(":")[1], raw))
            for name, raw in members:
                item = tarfile.TarInfo(name)
                item.size = len(raw)
                f.addfile(item, io.BytesIO(raw))

    make(data)
    assert verify_oci(archive) == 3
    make(b"changed")
    with pytest.raises(ValueError, match="digest mismatch"):
        verify_oci(archive)
    assert override(
        {"services": {"api": {"image": "pilot:1", "environment": {"secret": "x"}}}}, {"pilot:1": "offline:1"}
    ) == {"services": {"api": {"image": "offline:1", "pull_policy": "never"}}}
