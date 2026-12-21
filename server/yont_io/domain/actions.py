"""Journal-first confirmation of operator decisions. A pending request owns its alarm until replay."""

from datetime import UTC, datetime
from uuid import UUID

import psycopg

from .store import Jsonb, connect, digest, ensure_journal, identifier, lock_stream, transition


class DomainError(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def request_action(url, journal_url, site, aid, action_id, kind, details, actor):
    identity = {
        "action_id": str(action_id),
        "site_id": site,
        "alarm_id": str(aid),
        "action": kind,
        "details": details,
        "actor": actor,
    }
    with connect(url) as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (str(action_id),))
        alarm = db.execute(
            "SELECT * FROM alarms WHERE site_id=%s AND alarm_id=%s FOR UPDATE", (site, aid)
        ).fetchone()
        if not alarm:
            raise DomainError(404, "Unknown alarm")
        previous = db.execute("SELECT * FROM human_actions WHERE action_id=%s", (action_id,)).fetchone()
        if previous:
            if any(previous["body"][k] != v for k, v in identity.items()):
                raise DomainError(409, "action_id already used with different content")
        else:
            prior = db.execute(
                """SELECT 1 FROM human_actions WHERE body->>'alarm_id'=%s AND status='pending'""", (str(aid),)
            ).fetchone()
            if prior:
                raise DomainError(409, "Earlier action awaits journal confirmation")
            case = None
            if alarm["case_id"]:
                case = db.execute(
                    "SELECT * FROM maintenance_cases WHERE case_id=%s", (alarm["case_id"],)
                ).fetchone()
            if kind == "comment" and not (1 <= len(details.get("note", "").strip()) <= 2000):
                raise DomainError(422, "A comment of 1 to 2000 characters is required")
            if kind == "acknowledge" and alarm["acknowledged"]:
                raise DomainError(409, "Already acknowledged")
            if kind == "open_case" and case:
                raise DomainError(409, "Case already exists")
            if kind in {"handover", "accept_handover", "close_case"} and (
                not case or case["state"] != "open"
            ):
                raise DomainError(409, "Requires an open case")
            if kind == "handover" and (not details.get("to") or actor != case["owner_name"]):
                raise DomainError(409, "Current owner and next owner required")
            if kind == "accept_handover" and actor != case["pending_owner"]:
                raise DomainError(409, "Only the named recipient can accept")
            if kind == "close_case" and (actor != case["owner_name"] or not details.get("outcome")):
                raise DomainError(409, "Current owner and outcome required")
            first_transition = db.execute(
                "SELECT transition_id FROM event_changes WHERE alarm_id=%s AND kind='opened' ORDER BY changed_at,seq LIMIT 1",
                (aid,),
            ).fetchone()
            body = {
                **identity,
                "equipment_id": alarm["equipment_id"],
                "case_id": str(alarm["case_id"] or identifier("case", str(action_id))),
                "evidence": alarm["evidence"],
                "evidence_transition_id": str(first_transition["transition_id"])
                if first_transition
                else None,
                "observed_alarm_revision": alarm["revision"],
                "policy": "operator-actions-v1",
                "transition_id": str(identifier("action-transition", str(action_id))),
                "requested_at": datetime.now(UTC).isoformat(),
            }
            db.execute(
                "INSERT INTO human_actions VALUES (%s,%s,%s,'pending')",
                (action_id, Jsonb(body), digest(body)),
            )
    return deliver(url, journal_url, action_id)


def deliver(url, journal_url, action_id):
    with connect(url) as db:
        action = db.execute(
            "SELECT * FROM human_actions WHERE action_id=%s FOR UPDATE", (action_id,)
        ).fetchone()
        if not action:
            raise DomainError(404, "Unknown action")
        body = action["body"]
        response = {"action_id": str(action_id), "alarm_id": body["alarm_id"], "status": action["status"]}
        if action["status"] == "confirmed":
            return response
        try:
            with connect(journal_url) as journal:
                ensure_journal(journal)
                journal.execute(
                    """INSERT INTO human_journal(action_id,digest,body) VALUES (%s,%s,%s)
                    ON CONFLICT DO NOTHING""",
                    (action_id, action["digest"], Jsonb(body)),
                )
                stored = journal.execute(
                    "SELECT digest FROM human_journal WHERE action_id=%s", (action_id,)
                ).fetchone()
                if stored["digest"] != action["digest"]:
                    raise DomainError(409, "Journal digest conflict")
        except psycopg.OperationalError:
            return response
        apply(db, body)
        response["status"] = "confirmed"
        return response


def apply(db, body, recovering=False):
    aid, case_id, kind, actor, details = (
        body[k] for k in ("alarm_id", "case_id", "action", "actor", "details")
    )
    lock_stream(db, body["site_id"], body["equipment_id"])
    alarm = db.execute("SELECT * FROM alarms WHERE alarm_id=%s FOR UPDATE", (aid,)).fetchone()
    if not alarm or alarm["evidence"] != body["evidence"]:
        raise DomainError(409, "Original alarm or evidence requires reconciliation")
    if kind == "acknowledge":
        db.execute("UPDATE alarms SET acknowledged=true WHERE alarm_id=%s", (aid,))
    elif kind == "open_case":
        db.execute(
            "INSERT INTO maintenance_cases VALUES (%s,%s,'open',%s,NULL,%s)",
            (case_id, aid, details.get("owner") or actor, Jsonb(details)),
        )
        db.execute("UPDATE alarms SET case_id=%s WHERE alarm_id=%s", (case_id, aid))
    elif kind == "handover":
        db.execute("UPDATE maintenance_cases SET pending_owner=%s WHERE case_id=%s", (details["to"], case_id))
    elif kind == "accept_handover":
        db.execute(
            "UPDATE maintenance_cases SET owner_name=%s,pending_owner=NULL WHERE case_id=%s", (actor, case_id)
        )
    elif kind == "close_case":
        db.execute(
            "UPDATE maintenance_cases SET state='closed',details=details || %s WHERE case_id=%s",
            (Jsonb(details), case_id),
        )
    alarm = db.execute(
        "UPDATE alarms SET revision=revision+1 WHERE alarm_id=%s RETURNING *", (aid,)
    ).fetchone()
    transition(db, alarm, kind, body, UUID(body["transition_id"]), publish=not recovering)
    db.execute("UPDATE human_actions SET status='confirmed' WHERE action_id=%s", (body["action_id"],))


def recover_actions(url, journal_url, site):
    """Run with outgoing delivery isolated after primary rollback and source replay."""
    with connect(journal_url) as journal:
        entries = journal.execute(
            "SELECT * FROM human_journal WHERE body->>'site_id'=%s ORDER BY journal_seq", (site,)
        ).fetchall()
    count = 0
    with connect(url) as db:
        for entry in entries:
            body = entry["body"]
            if digest(body) != entry["digest"]:
                raise DomainError(409, "Invalid journal record")
            prior = db.execute(
                "SELECT * FROM human_actions WHERE action_id=%s FOR UPDATE", (entry["action_id"],)
            ).fetchone()
            if prior and prior["digest"] != entry["digest"]:
                raise DomainError(409, "Primary digest conflict")
            if prior and prior["status"] == "confirmed":
                continue
            if not prior:
                db.execute(
                    "INSERT INTO human_actions VALUES (%s,%s,%s,'pending')",
                    (entry["action_id"], Jsonb(body), entry["digest"]),
                )
            apply(db, body, recovering=True)
            count += 1
    return count


def rotate_publication_epoch(url, site, recovery_id):
    """Operator invokes once per recovery after source replay and human action reconciliation."""
    with connect(url) as db:
        if not db.execute(
            """INSERT INTO publication_recoveries(site_id,recovery_id) VALUES (%s,%s)
            ON CONFLICT DO NOTHING RETURNING site_id""",
            (site, recovery_id),
        ).fetchone():
            return False
        streams = db.execute(
            "SELECT equipment_id FROM streams WHERE site_id=%s ORDER BY equipment_id FOR UPDATE", (site,)
        ).fetchall()
        for stream in streams:
            generation = identifier("recovery", site, stream["equipment_id"], str(recovery_id))
            db.execute(
                "UPDATE streams SET generation=%s, seq=0, baseline_snapshot=true WHERE site_id=%s AND equipment_id=%s",
                (generation, site, stream["equipment_id"]),
            )
        db.execute("UPDATE event_outbox SET status='review' WHERE site_id=%s AND status='pending'", (site,))
        return True
