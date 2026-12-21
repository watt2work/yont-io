"""Site-local hydro model artifacts and the Events advisory replay path."""

import hashlib
import json
from functools import cache
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator

from .admin_operations import module_connections_enabled
from .auth import Principal, get_principal, require_asset, require_role
from .config import settings
from .db import connect
from .hydro_models import predict_case, reference_run, site_feature_schema, train_case, train_uploaded_case
from .workspace import assets_for, at_site


class HydroRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def route(request):
            try:
                return await handle(request)
            except RequestValidationError as error:
                # Invalid feature input may include non-finite values that cannot be echoed in JSON.
                detail = [{key: issue[key] for key in ("loc", "msg", "type")} for issue in error.errors()]
                raise HTTPException(422, detail) from error

        return route


router = APIRouter(route_class=HydroRoute)
User = Annotated[Principal, Depends(get_principal)]
Equipment = Annotated[str, StringConstraints(min_length=1, max_length=200)]
Version = Annotated[str, StringConstraints(min_length=1, max_length=200)]
Generation = Annotated[int, Field(ge=0, le=2**63 - 1)]
FeatureKey = Annotated[str, StringConstraints(min_length=1, max_length=80)]
FeatureValue = Annotated[float, Field(strict=True, allow_inf_nan=False)]
Features = Annotated[dict[FeatureKey, FeatureValue], Field(min_length=1, max_length=64)]
ObservationId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,119}$")]
MANAGERS = {"admin", "fde"}
MAX_UPLOAD_BYTES = 1024 * 1024
SCOPE = "site_id=%s AND equipment_id=%s AND case_id=%s"
EVIDENCE_COLUMNS = (
    "site_id,equipment_id,case_id,observation_id,observed_at,source,input_sha256,"
    "version,generation,result,evaluated_at"
)


class Target(BaseModel):
    model_config = ConfigDict(extra="forbid")

    equipment_id: Equipment


class ModelDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csv: str = Field(min_length=1, max_length=MAX_UPLOAD_BYTES)
    source_kind: Literal["synthetic", "bench", "site-history"]

    @field_validator("csv")
    @classmethod
    def size_in_bytes(cls, text):
        try:
            size = len(text.encode("utf-8"))
        except UnicodeEncodeError as error:
            raise ValueError("Training CSV must use UTF-8.") from error
        if size > MAX_UPLOAD_BYTES:
            raise ValueError("Training CSV must be at most 1 MiB in UTF-8.")
        return text


class Training(Target):
    dataset: ModelDataset | None = None


class Prediction(Target):
    version: Version | None = None
    features: Features


class Deployment(Target):
    version: UUID | None
    expected_generation: Generation | None = None
    operation: Literal["promote", "rollback"] = "promote"


class Observation(Target):
    observation_id: ObservationId
    observed_at: AwareDatetime
    source: Literal["replay", "synthetic"] = "replay"
    expected_generation: Generation | None = None
    features: Features


@cache
def case_catalog():
    entries = json.loads((Path(__file__).parent / "hydro_data" / "cases.json").read_text(encoding="utf-8"))
    return {entry["id"]: entry for entry in entries}


def case_entry(case_id):
    case = case_catalog().get(case_id)
    if not case:
        raise HTTPException(404, "Hydro case not found.")
    return case


def local_site(p, requested):
    site = at_site(p, requested)
    if site != settings.site_id:
        raise HTTPException(403, "Hydro cases are scoped to the current site installation.")
    return site


def is_hydro(db, site):
    return db.execute(
        "SELECT 1 FROM sw_asset WHERE site_id=%s AND id=%s AND kind='site' AND technology='hydro'",
        (site, site),
    ).fetchone() is not None


def hydro_equipment(db, p, site):
    if not is_hydro(db, site):
        return []
    return [
        {key: row[key] for key in ("id", "name", "kind")}
        for row in assets_for(db, p, site)
        if row["kind"] != "site" and row["technology"] in (None, "hydro")
    ]


def check_equipment(db, p, site, equipment):
    # Check the grant before looking up an equipment id or disclosing its technology.
    require_asset(p, site, equipment)
    if not is_hydro(db, site) or not db.execute(
        """SELECT 1 FROM sw_asset WHERE site_id=%s AND id=%s AND kind<>'site'
           AND (technology IS NULL OR technology='hydro')""",
        (site, equipment),
    ).fetchone():
        raise HTTPException(404, "Hydro equipment not found.")


def run_metadata(run):
    return {key: value for key, value in run.items() if key != "model"}


def trained_metadata(row):
    return {**row["metadata"], "version": row["version"], "created_at": row["created_at"], "kind": "trained"}


def model_row(db, scope, version):
    row = db.execute(
        "SELECT model,metadata FROM sw_hydro_model_version WHERE " + SCOPE + " AND version=%s",
        (*scope, version),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Hydro model version not found.")
    return row


def shadow_state(db, scope):
    head = db.execute(
        "SELECT version,generation,changed_at FROM sw_hydro_shadow_head WHERE " + SCOPE + " AND generation>0",
        scope,
    ).fetchone()
    history = db.execute(
        """SELECT operation,prior_version,version,generation,changed_at FROM sw_hydro_shadow_history WHERE """
        + SCOPE + " ORDER BY generation DESC",
        scope,
    ).fetchall()
    return {"shadow": head, "history": history}


def evaluate(case_id, model, features):
    try:
        return predict_case(case_id, model, features)
    except (ValueError, OverflowError) as error:
        raise HTTPException(422, str(error)) from error


@router.get("/hydro-cases")
def listing(p: User, site_id: str | None = None):
    site = local_site(p, site_id)
    with connect() as db:
        equipment = hydro_equipment(db, p, site)
        events_enabled = module_connections_enabled(db, site, {"events"})
    return {
        "site_id": site,
        "can_manage": bool(p.roles & MANAGERS),
        "events_enabled": events_enabled,
        "equipment": equipment,
        "cases": list(case_catalog().values()) if equipment else [],
    }


@router.get("/hydro-cases/{case_id}")
def detail(case_id: str, p: User, site_id: str | None = None, equipment_id: Equipment | None = None):
    site = local_site(p, site_id)
    case = case_entry(case_id)
    versions = []
    state = {"shadow": None, "history": []}
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        events_enabled = module_connections_enabled(db, site, {"events"})
        if equipment_id is None:
            if not hydro_equipment(db, p, site):
                raise HTTPException(404, "Hydro case not found.")
        else:
            check_equipment(db, p, site, equipment_id)
            scope = (site, equipment_id, case_id)
            versions = [
                trained_metadata(row)
                for row in db.execute(
                    "SELECT metadata,version,created_at FROM sw_hydro_model_version WHERE " + SCOPE
                    + " ORDER BY created_at DESC,version DESC",
                    scope,
                )
            ]
            if events_enabled:
                state = shadow_state(db, scope)
    return {
        "case": case,
        "reference": {**run_metadata(reference_run(case_id)), "kind": "reference"},
        "site_features": site_feature_schema(case_id),
        "versions": versions,
        "events_enabled": events_enabled,
        **state,
    }


@router.post("/hydro-cases/{case_id}/train")
def train(case_id: str, body: Training, p: User, site_id: str | None = None):
    require_role(p, *MANAGERS)
    site = local_site(p, site_id)
    case_entry(case_id)
    with connect() as db:
        check_equipment(db, p, site, body.equipment_id)
        if body.dataset is None:
            run = train_case(case_id)
        else:
            try:
                run = train_uploaded_case(case_id, body.dataset.csv, body.dataset.source_kind)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
        metadata = run_metadata(run)
        metadata["model_version"] = metadata.pop("version")
        row = db.execute(
            """INSERT INTO sw_hydro_model_version(site_id,equipment_id,case_id,metadata,model,trained_by)
               VALUES (%s,%s,%s,%s,%s,%s) RETURNING metadata,version,created_at""",
            (site, body.equipment_id, case_id, Jsonb(metadata), Jsonb(run["model"]), p.subject),
        ).fetchone()
    return trained_metadata(row)


@router.post("/hydro-cases/{case_id}/predict")
def predict(case_id: str, body: Prediction, p: User, site_id: str | None = None):
    site = local_site(p, site_id)
    case_entry(case_id)
    with connect() as db:
        check_equipment(db, p, site, body.equipment_id)
        try:
            pinned = UUID(body.version) if body.version is not None else None
        except ValueError:
            pinned = None
        if pinned is None:
            reference = reference_run(case_id)
            if body.version not in (None, reference["version"]):
                raise HTTPException(404, "Hydro model version not found.")
            model, version, kind = reference["model"], reference["version"], "reference"
        else:
            model = model_row(db, (site, body.equipment_id, case_id), pinned)["model"]
            version, kind = pinned, "trained"
    return {
        "case_id": case_id,
        "equipment_id": body.equipment_id,
        "version": version,
        "kind": kind,
        "result": evaluate(case_id, model, body.features),
    }


@router.put("/events/hydro-models/{case_id}")
def deploy_shadow(case_id: str, body: Deployment, p: User, site_id: str | None = None):
    require_role(p, *MANAGERS)
    site = local_site(p, site_id)
    case_entry(case_id)
    scope = (site, body.equipment_id, case_id)
    with connect() as db:
        check_equipment(db, p, site, body.equipment_id)
        db.execute(
            """INSERT INTO sw_hydro_shadow_head(site_id,equipment_id,case_id) VALUES (%s,%s,%s)
               ON CONFLICT (site_id,equipment_id,case_id) DO NOTHING""",
            scope,
        )
        head = db.execute(
            "SELECT version,generation FROM sw_hydro_shadow_head WHERE " + SCOPE + " FOR UPDATE", scope
        ).fetchone()
        if body.version == head["version"]:
            return shadow_state(db, scope)
        if body.expected_generation not in (None, head["generation"]):
            raise HTTPException(409, "The shadow deployment generation has changed.")
        if body.version is not None:
            run = model_row(db, scope, body.version)
            if run["metadata"].get("eligible") is not True:
                raise HTTPException(409, "This model has not met the shadow replay criteria.")
        if body.operation == "rollback" and (
            body.version is None or not db.execute(
                "SELECT 1 FROM sw_hydro_shadow_history WHERE " + SCOPE + " AND version=%s",
                (*scope, body.version),
            ).fetchone()
        ):
            raise HTTPException(409, "Rollback requires a previously deployed version.")
        generation = head["generation"] + 1
        changed = db.execute(
            "UPDATE sw_hydro_shadow_head SET version=%s,generation=%s,changed_at=clock_timestamp() WHERE " + SCOPE
            + " RETURNING changed_at",
            (body.version, generation, *scope),
        ).fetchone()
        db.execute(
            """INSERT INTO sw_hydro_shadow_history
                 (site_id,equipment_id,case_id,generation,operation,prior_version,version,actor,changed_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                *scope, generation, body.operation if body.version is not None else "deactivate",
                head["version"], body.version, p.subject, changed["changed_at"],
            ),
        )
        return shadow_state(db, scope)


def previous_observation(db, scope, body, digest):
    row = db.execute(
        "SELECT " + EVIDENCE_COLUMNS + " FROM sw_hydro_shadow_observation WHERE " + SCOPE + " AND observation_id=%s",
        (*scope, body.observation_id),
    ).fetchone()
    if row and (row["observed_at"], row["source"], row["input_sha256"]) != (body.observed_at, body.source, digest):
        raise HTTPException(409, "This observation id already identifies different input.")
    return row


@router.post("/events/hydro-models/{case_id}/observations")
def evaluate_observation(case_id: str, body: Observation, p: User, site_id: str | None = None):
    require_role(p, *MANAGERS)
    site = local_site(p, site_id)
    case_entry(case_id)
    scope = (site, body.equipment_id, case_id)
    with connect() as db:
        check_equipment(db, p, site, body.equipment_id)
        # Keep the head pinned through scoring and also allow concurrent observations for the same model.
        head = db.execute(
            "SELECT version,generation FROM sw_hydro_shadow_head WHERE " + SCOPE + " FOR SHARE", scope
        ).fetchone()
        encoded = json.dumps(body.features, sort_keys=True, separators=(",", ":"), allow_nan=False)
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        existing = previous_observation(db, scope, body, digest)
        if existing:
            return existing
        if not head or head["version"] is None:
            raise HTTPException(409, "There is no active shadow deployment for this equipment and case.")
        if body.expected_generation not in (None, head["generation"]):
            raise HTTPException(409, "The shadow deployment generation has changed.")
        version = head["version"]
        model = model_row(db, scope, version)["model"]
        result = evaluate(case_id, model, body.features)
        inserted = db.execute(
            """INSERT INTO sw_hydro_shadow_observation
               (site_id,equipment_id,case_id,observation_id,observed_at,source,input_sha256,version,generation,result,actor)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (site_id,equipment_id,case_id,observation_id) DO NOTHING RETURNING """ + EVIDENCE_COLUMNS,
            (
                *scope, body.observation_id, body.observed_at, body.source, digest, version, head["generation"],
                Jsonb(result), p.subject,
            ),
        ).fetchone()
        return inserted or previous_observation(db, scope, body, digest)


@router.get("/events/hydro-models/{case_id}/observations")
def observations(
    case_id: str,
    equipment_id: Equipment,
    p: User,
    site_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
):
    site = local_site(p, site_id)
    case_entry(case_id)
    with connect() as db:
        check_equipment(db, p, site, equipment_id)
        items = db.execute(
            "SELECT " + EVIDENCE_COLUMNS + " FROM sw_hydro_shadow_observation WHERE " + SCOPE
            + " ORDER BY evaluated_at DESC,observation_id DESC LIMIT %s",
            (site, equipment_id, case_id, limit),
        ).fetchall()
    return {"items": items}
