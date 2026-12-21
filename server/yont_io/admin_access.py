"""Facility groups, effective roles and named operational responsibilities."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field, StringConstraints, model_validator

from .auth import ROLES, Principal, get_principal, require_role
from .db import connect
from .workspace import at_site, audit

router = APIRouter(prefix="/admin/access")
User = Annotated[Principal, Depends(get_principal)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]


def scope(p):
    require_role(p, "admin")
    return at_site(p, None)


def directory(db, site):
    return db.execute(
        """SELECT subject,display_name,roles,active,equipment,
        ARRAY(SELECT DISTINCT r FROM unnest(u.roles || ARRAY(SELECT unnest(g.roles)
              FROM sw_access_group g WHERE g.site_id=%s AND u.subject=ANY(g.members))) r ORDER BY r) effective_roles
        FROM sw_user u WHERE %s=ANY(sites) ORDER BY display_name,subject""",
        (site, site),
    ).fetchall()


def site_roles(db, row, site):
    """Effective roles on `site`. A platform admin holds every role on the installation site, computed here
    on each request (never stored), so it disappears the moment `platform_admin` is removed."""
    if row and row.get("platform_admin"):
        return dict(row, roles=sorted(ROLES), sites=sorted(set(row["sites"]) | {site}))
    if row and site in row["sites"]:
        groups = db.execute(
            "SELECT DISTINCT unnest(roles) AS role FROM sw_access_group WHERE site_id=%s AND %s=ANY(members)",
            (site, row["subject"]),
        ).fetchall()
        return dict(row, roles=sorted(set(row["roles"]) | {g["role"] for g in groups}))
    return row


class Group(BaseModel):
    name: Name
    roles: list[str] = Field(max_length=7)
    members: list[str] = Field(max_length=1000)


class Duty(BaseModel):
    module: Name
    duty: Name
    subject: str | None = None
    group_id: UUID | None = None

    @model_validator(mode="after")
    def assignee(self):
        if bool(self.subject) == bool(self.group_id):
            raise ValueError("Select one assignee")
        return self


def full_admin(p):
    site = scope(p)
    if p.equipment_ids is not None:
        raise HTTPException(403, "Tesis genelinde yönetim izni gerekli.")
    return site


@router.get("/directory")
def read_directory(p: User):
    site = full_admin(p)
    with connect() as db:
        return {
            "users": directory(db, site),
            "groups": db.execute(
                "SELECT * FROM sw_access_group WHERE site_id=%s ORDER BY name", (site,)
            ).fetchall(),
            "duties": db.execute(
                """SELECT d.*,g.name AS group_name FROM sw_responsibility d LEFT JOIN sw_access_group g
                                    ON g.id=d.group_id WHERE d.site_id=%s ORDER BY module,duty""",
                (site,),
            ).fetchall(),
        }


@router.put("/groups/{ident}")
def group(ident: UUID, body: Group, p: User):
    site = full_admin(p)
    if not set(body.roles) <= ROLES:
        raise HTTPException(422)
    with connect() as db:
        known = {u["subject"] for u in directory(db, site)}
        if not set(body.members) <= known:
            raise HTTPException(422)
        try:
            row = db.execute(
                """INSERT INTO sw_access_group(id,site_id,name,roles,members) VALUES(%s,%s,%s,%s,%s)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name,roles=excluded.roles,members=excluded.members
                WHERE sw_access_group.site_id=excluded.site_id RETURNING id""",
                (ident, site, body.name, sorted(set(body.roles)), sorted(set(body.members))),
            ).fetchone()
        except UniqueViolation as exc:
            raise HTTPException(409) from exc
        if not row:
            raise HTTPException(404)
        audit(db, p, site, "access", "group", {"id": str(ident)})
        return row


@router.put("/responsibilities/{ident}")
def responsibility(ident: UUID, body: Duty, p: User):
    site = full_admin(p)
    with connect() as db:
        if body.subject and body.subject not in {u["subject"] for u in directory(db, site)}:
            raise HTTPException(422)
        if (
            body.group_id
            and not db.execute(
                "SELECT 1 FROM sw_access_group WHERE id=%s AND site_id=%s FOR KEY SHARE",
                (body.group_id, site),
            ).fetchone()
        ):
            raise HTTPException(422)
        row = db.execute(
            """INSERT INTO sw_responsibility(id,site_id,module,duty,subject,group_id) VALUES(%s,%s,%s,%s,%s,%s)
            ON CONFLICT(id) DO UPDATE SET module=excluded.module,duty=excluded.duty,subject=excluded.subject,group_id=excluded.group_id
            WHERE sw_responsibility.site_id=excluded.site_id RETURNING id""",
            (ident, site, body.module, body.duty, body.subject, body.group_id),
        ).fetchone()
        if not row:
            raise HTTPException(404)
        audit(db, p, site, "access", "responsibility", {"id": str(ident)})
        return row


@router.delete("/groups/{ident}", status_code=204)
def delete_group(ident: UUID, p: User):
    delete_record("sw_access_group", ident, p)


@router.delete("/responsibilities/{ident}", status_code=204)
def delete_duty(ident: UUID, p: User):
    delete_record("sw_responsibility", ident, p)


def delete_record(table, ident, p):
    site = full_admin(p)
    with connect() as db:
        if not db.execute(
            f"DELETE FROM {table} WHERE site_id=%s AND id=%s RETURNING id", (site, ident)
        ).fetchone():
            raise HTTPException(404)
        audit(db, p, site, "access", "delete", {"type": table, "id": str(ident)})


@router.delete("/users/{subject}", status_code=204)
def revoke(subject: str, p: User):
    site = full_admin(p)
    if subject == p.subject:
        raise HTTPException(409)
    with connect() as db:
        if not db.execute(
            """UPDATE sw_user SET active=false,roles='{}',equipment='{}',local_override=true
            WHERE subject=%s AND sites=ARRAY[%s] RETURNING subject""",
            (subject, site),
        ).fetchone():
            raise HTTPException(404)
        db.execute(
            "UPDATE sw_access_group SET members=array_remove(members,%s) WHERE site_id=%s AND %s=ANY(members)",
            (subject, site, subject),
        )
        db.execute("DELETE FROM sw_module_fde WHERE site_id=%s AND subject=%s", (site, subject))
        db.execute("DELETE FROM sw_responsibility WHERE site_id=%s AND subject=%s", (site, subject))
        audit(db, p, site, "access", "revoke", {"subject": subject})
