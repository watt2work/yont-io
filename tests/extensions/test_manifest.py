import base64
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import HTTPException
from pydantic import ValidationError
from yont_io.extensions import (
    Apply,
    ReleaseManifest,
    check_signature,
    confirm_target,
    release_digest,
    signed_bytes,
)


def package(*, core_min="0.1.0", core_max="0.2.0"):
    return ReleaseManifest(
        release_id="continuity-r1", instance_id="site-alpha", site_id="hes-a",
        core_min=core_min, core_max_exclusive=core_max, modules=[{
            "id": "custom-continuity", "name": "Üretim Sürekliliği", "version": "1.0.0",
            "description": "İki ölçüm için sınırlı veri görünümü.", "view": "series_board",
            "signals": ["active_power", "bearing_temperature"],
        }],
    )


def test_detached_signature_rejects_changed_content_and_wrong_installation(tmp_path):
    key = Ed25519PrivateKey.generate()
    pub = tmp_path / "release.pem"
    pub.write_bytes(key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    manifest = package()
    signature = base64.b64encode(key.sign(signed_bytes(manifest))).decode()
    check_signature(manifest, signature, pub)
    assert Apply(manifest=manifest, signature=signature, expected_generation=1, reason="Pilot proof").signature == signature
    assert release_digest(ReleaseManifest(**json.loads(manifest.model_dump_json()))) == release_digest(manifest)
    confirm_target(manifest, "site-alpha", "hes-a")
    with pytest.raises(HTTPException, match="kurulum"):
        confirm_target(manifest, "site-beta", "hes-b")
    with pytest.raises(HTTPException, match="imzası"):
        check_signature(manifest.model_copy(update={"release_id": "tampered"}), signature, pub)


def test_core_range_and_whitelist_are_enforced():
    with pytest.raises(HTTPException, match="çekirdek"):
        confirm_target(package(core_min="0.2.0", core_max="0.3.0"), "site-alpha", "hes-a")
    invalid = package().model_dump()
    invalid["modules"][0]["view"] = "arbitrary-script"
    with pytest.raises(ValidationError):
        ReleaseManifest.model_validate(invalid)
    invalid["modules"][0]["view"] = "series_board"
    invalid["modules"][0]["signals"] *= 2
    with pytest.raises(ValidationError):
        ReleaseManifest.model_validate(invalid)
