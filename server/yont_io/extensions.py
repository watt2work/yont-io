"""Signed declarative module/model releases owned by the local installation."""

import hashlib
import json
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path
from typing import Annotated, Literal, Self

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import CORE_VERSION, model_runtime
from .auth import Principal, get_principal, require_role, require_site
from .config import settings
from .db import connect
from .release_domains import LEGACY_DOMAINS

DOMAIN = b"yont-io.release.manifest.v1\x00"
router = APIRouter(prefix="/extensions")
Version = Annotated[str, Field(pattern=r"^\d{1,6}\.\d{1,6}\.\d{1,6}$")]
Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]
Checksum = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Signal = Literal["active_power", "bearing_temperature"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class ExtensionModule(Strict):
    id: str = Field(pattern=r"^custom-[a-z0-9][a-z0-9-]{0,44}$")
    name: str = Field(min_length=2, max_length=80)
    version: Version
    description: str = Field(min_length=5, max_length=240)
    view: Literal["series_board"]
    signals: list[Signal] = Field(min_length=1, max_length=2)

    @model_validator(mode="after")
    def unique_signals(self) -> Self:
        if len(self.signals) != len(set(self.signals)):
            raise ValueError("Duplicate signal in module")
        return self


class ExtensionModel(Strict):
    id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_./-]{1,119}$")
    task: Literal["code", "generate"]
    filename: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)*\.gguf$", max_length=144)
    bytes: int = Field(ge=1, le=16_000_000_000)
    sha256: Checksum
    revision: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{1,95}$")
    license: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9-+.]{1,79}$")
    runner: Literal["llama-server"] = "llama-server"


class ReleaseManifest(Strict):
    schema_version: Literal[1] = 1
    release_id: Identifier
    instance_id: Identifier
    site_id: Identifier
    core_min: Version
    core_max_exclusive: Version
    modules: list[ExtensionModule] = Field(default_factory=list, max_length=12)
    models: list[ExtensionModel] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if version(self.core_min) >= version(self.core_max_exclusive):
            raise ValueError("Incompatible core range")
        groups = ([m.id for m in self.modules], [m.id for m in self.models], [m.task for m in self.models])
        if any(len(group) != len(set(group)) for group in groups):
            raise ValueError("Duplicate module, model or model task")
        return self


class Apply(Strict):
    manifest: ReleaseManifest
    signature: str = Field(pattern=r"^[A-Za-z0-9+/]{86}==$")
    expected_generation: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=500)


class Rollback(Strict):
    site_id: Identifier
    target_generation: int = Field(ge=1)
    expected_generation: int = Field(ge=2)
    reason: str = Field(min_length=3, max_length=500)


def version(value):
    return tuple(int(part) for part in value.split("."))


def signed_bytes(manifest: ReleaseManifest, domain: bytes = DOMAIN) -> bytes:
    return domain + json.dumps(
        manifest.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()


def release_digest(manifest: ReleaseManifest, domain: bytes = DOMAIN) -> str:
    return hashlib.sha256(signed_bytes(manifest, domain)).hexdigest()


def check_signature(manifest, signature, key_path):
    """Verify the detached signature; return the domain it was made under (the current one, or a legacy one)."""
    import base64

    if not key_path:
        raise HTTPException(503, "Bağımsız yayın doğrulama anahtarı yapılandırılmadı.")
    try:
        key = load_pem_public_key(Path(key_path).read_bytes())
        raw = base64.b64decode(signature, validate=True)
    except (OSError, TypeError, ValueError, AttributeError) as exc:
        raise HTTPException(422, "Yayın imzası doğrulanamadı.") from exc
    for domain in (DOMAIN, *LEGACY_DOMAINS):
        try:
            key.verify(raw, signed_bytes(manifest, domain))
        except (TypeError, ValueError, AttributeError, InvalidSignature):
            continue
        return domain
    raise HTTPException(422, "Yayın imzası doğrulanamadı.")


def release_key():
    key = settings.release_public_key_file
    if not key and settings.mode == "pilot":
        key = settings.signing_public_key_path
    return key


def confirm_target(manifest, instance_id, site_id, core=CORE_VERSION):
    if (manifest.instance_id, manifest.site_id) != (instance_id, site_id):
        raise HTTPException(403, "İmzalı yayın bu kurulum ve tesis için düzenlenmemiş.")
    if not version(manifest.core_min) <= version(core) < version(manifest.core_max_exclusive):
        raise HTTPException(422, "Yayın çekirdek sürümüyle uyumlu değil.")


def install(db):
    db.execute("INSERT INTO sw_extension_head(site_id) VALUES(%s) ON CONFLICT DO NOTHING", (settings.site_id,))


def active_release(db, site_id):
    return db.execute(
        """SELECT r.*,h.generation FROM sw_extension_head h JOIN sw_extension_release r ON r.digest=h.active_digest
           WHERE h.site_id=%s""",
        (site_id,),
    ).fetchone()


def active_modules(db, base, site_id):
    release = active_release(db, site_id)
    if not release:
        return dict(base)
    modules = {
        item["id"]: {
            **item,
            "permission": "site:read",
            "route": "/modules/" + item["id"],
            "release_digest": release["digest"],
        }
        for item in release["manifest"]["modules"]
    }
    return {**base, **modules}


def active_model(db, site_id, task):
    release = active_release(db, site_id)
    if not release:
        return None
    return next((m for m in release["manifest"]["models"] if m["task"] == task), None)


def catalog_models(db, site_id):
    release = active_release(db, site_id)
    if not release:
        return []
    return release["manifest"]["models"]


def verify_models(manifest: ReleaseManifest):
    if not manifest.models:
        return []
    root = settings.model_root.resolve()
    runner = shutil.which("llama-server")
    if not runner:
        raise HTTPException(503, "Uyumluluk yoklaması için yerel llama-server bulunamadı.")
    evidence = []
    for candidate in manifest.models:
        entry = candidate.model_dump(mode="json")
        file = (root / entry["filename"]).resolve()
        if not file.is_relative_to(root) or file != root / entry["filename"]:
            raise HTTPException(422, "Model dosyası kurulumun model kökünde bulunmalı.")
        try:
            model_runtime.check_file(file, entry)
            with socket.socket() as testing_port:
                testing_port.bind(("127.0.0.1", 0))
                port = testing_port.getsockname()[1]
            with tempfile.TemporaryDirectory(prefix="yont-io-release-probe-") as temp:
                report = Path(temp) / "evidence.json"
                model_runtime.probe(entry, root, port, runner, report)
                evidence.append(json.loads(report.read_text()))
        except (OSError, ValueError, RuntimeError, AssertionError, KeyError, subprocess.SubprocessError) as exc:
            raise HTTPException(422, "Yerel model özeti veya uyumluluk yoklaması başarısız.") from exc
    return evidence


def check_installation(p: Principal, site: str):
    require_role(p, "fde")
    require_site(p, site)
    if p.equipment_ids is not None or site != settings.site_id:
        raise HTTPException(403, "Yayın işlemi için kurulumun tesis geneli FDE yetkisi gerekli.")


def head(db, site, lock=False):
    row = db.execute(
        "SELECT generation,active_digest FROM sw_extension_head WHERE site_id=%s" + (" FOR UPDATE" if lock else ""),
        (site,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Kurulum yayın kaydı bulunamadı.")
    return row


def check_generation(current, expected):
    if current["generation"] != expected:
        raise HTTPException(409, "Yayın başlığı başka bir oturumda değişti.")


def transition(db, site, current, target, operation, reason, actor):
    next_generation = current["generation"] + 1
    db.execute(
        "UPDATE sw_extension_head SET generation=%s,active_digest=%s WHERE site_id=%s",
        (next_generation, target, site),
    )
    db.execute(
        """INSERT INTO sw_extension_history(site_id,generation,operation,prior_digest,active_digest,actor,reason)
           VALUES(%s,%s,%s,%s,%s,%s,%s)""",
        (site, next_generation, operation, current["active_digest"], target, actor, reason),
    )
    return {"site_id": site, "generation": next_generation, "active_digest": target}


@router.get("/state")
def state(site_id: str, p: Principal = Depends(get_principal)):
    check_installation(p, site_id)
    with connect() as db:
        current = head(db, site_id)
        release = active_release(db, site_id)
        history = db.execute(
            """SELECT generation,operation,prior_digest,active_digest,actor,reason,changed_at
               FROM sw_extension_history WHERE site_id=%s ORDER BY generation DESC LIMIT 100""",
            (site_id,),
        ).fetchall()
    return {"site_id": site_id, "instance_id": settings.instance_id, "core_version": CORE_VERSION,
            **current, "release": release, "history": history}


@router.post("/apply")
def apply(body: Apply, p: Principal = Depends(get_principal)):
    manifest = body.manifest
    site = manifest.site_id
    check_installation(p, site)
    confirm_target(manifest, settings.instance_id, settings.site_id)
    domain = check_signature(manifest, body.signature, release_key())
    digest = release_digest(manifest, domain)
    with connect() as db:
        check_generation(head(db, site), body.expected_generation)
    evidence = verify_models(manifest)
    with connect() as db:
        current = head(db, site, lock=True)
        check_generation(current, body.expected_generation)
        if digest == current["active_digest"]:
            return {"site_id": site, **current}
        claimed = db.execute(
            "SELECT digest FROM sw_extension_release WHERE release_id=%s", (manifest.release_id,)
        ).fetchone()
        if claimed and claimed["digest"] != digest:
            raise HTTPException(409, "Sürüm kimliği başka bir imzalı içeriğe ait.")
        db.execute(
            """INSERT INTO sw_extension_release(digest,release_id,manifest,signature,model_evidence) VALUES(%s,%s,%s,%s,%s)
               ON CONFLICT(digest) DO NOTHING""",
            (digest, manifest.release_id, Jsonb(manifest.model_dump(mode="json")), body.signature, Jsonb(evidence)),
        )
        return transition(db, site, current, digest, "apply", body.reason, p.subject)


@router.post("/rollback")
def rollback(body: Rollback, p: Principal = Depends(get_principal)):
    site = body.site_id
    check_installation(p, site)
    with connect() as db:
        current = head(db, site)
        check_generation(current, body.expected_generation)
        if body.target_generation >= current["generation"]:
            raise HTTPException(422, "Önceki bir nesil seçin.")
        target = None
        if body.target_generation != 1:
            past = db.execute(
                "SELECT active_digest FROM sw_extension_history WHERE site_id=%s AND generation=%s",
                (site, body.target_generation),
            ).fetchone()
            if not past:
                raise HTTPException(404, "Seçilen yayın nesli bulunamadı.")
            target = past["active_digest"]
        saved = db.execute("SELECT manifest,signature FROM sw_extension_release WHERE digest=%s", (target,)).fetchone()
    if saved:
        manifest = ReleaseManifest.model_validate(saved["manifest"])
        confirm_target(manifest, settings.instance_id, settings.site_id)
        domain = check_signature(manifest, saved["signature"], release_key())
        if release_digest(manifest, domain) != target:
            raise HTTPException(409, "Geri dönüş paketinin özeti değişti.")
        verify_models(manifest)
    with connect() as db:
        current = head(db, site, lock=True)
        check_generation(current, body.expected_generation)
        return transition(db, site, current, target, "rollback", body.reason, p.subject)
