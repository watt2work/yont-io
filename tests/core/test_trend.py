from uuid import uuid4

from psycopg.types.json import Jsonb
from yont_io.db import connect


def test_equipment_library_visibility_and_revisions(installation, login):
    c = installation
    path = "/api/v1/trend/items"
    scope = {"site_id": "hes-a", "equipment_id": "generator-1"}
    body = {
        "name": "Bearing inspection",
        "payload": {
            "kind": "context",
            "start": 20,
            "end": 35,
            "category": "maintenance",
            "note": "Inspected",
        },
    }
    assert c.get(path, params=scope).status_code == 401
    login(c, "engineer")
    item = c.post(path, params=scope, json=body)
    assert item.status_code == 201
    row = item.json()
    resource = path + "/" + row["id"]
    revision = {**scope, "revision": 1}
    assert c.get(path, params={**scope, "site_id": "other"}).status_code == 403
    assert c.get(path, params={**scope, "equipment_id": "missing"}).status_code == 404
    assert (
        c.post(path, params=scope, json={**body, "payload": {**body["payload"], "end": 10}}).status_code
        == 422
    )
    login(c, "operator")
    assert c.get(path, params=scope).json() == {"items": []}
    login(c, "engineer")
    assert c.put(resource, params=revision, json={**body, "shared": True}).json()["revision"] == 2
    assert c.put(resource, params=revision, json=body).status_code == 409
    assert c.delete(resource, params=revision).status_code == 409
    login(c, "operator")
    assert c.get(path, params=scope).json()["items"][0]["id"] == row["id"]
    assert c.delete(resource, params={**scope, "revision": 2}).status_code == 404
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['turbine-1'] WHERE subject='operator'")
    assert c.get(path, params=scope).status_code == 403
    login(c, "engineer")
    assert c.delete(resource, params={**scope, "revision": 2}).status_code == 204


def test_python_tag_tracks_equipment_job_and_release_withdrawal(installation, login):
    c = installation
    login(c, "engineer")
    scope = {"site_id": "hes-a", "equipment_id": "generator-1"}
    artifact, job = uuid4(), uuid4()
    with connect() as db:
        db.execute(
            """INSERT INTO sw_artifact(id,site_id,author,title,description,version,source_html,
                      equipment_ids,digest,status) VALUES(%s,'hes-a','engineer','calc','','1','x',
                      ARRAY['generator-1'],'test-digest','published')""",
            (artifact,),
        )
        db.execute(
            """INSERT INTO sw_artifact_job(id,artifact_id,digest,site_id,subject,selector,state,result)
                      VALUES(%s,%s,'test-digest','hes-a','engineer',%s,'succeeded',%s)""",
            (
                job,
                artifact,
                Jsonb({"equipment_id": "generator-1"}),
                Jsonb({"samples": [{"source_time": "2026-01-01T00:00:00Z", "value": 7.5}]}),
            ),
        )
    path = "/api/v1/trend/items"
    body = {
        "name": "Python tag",
        "shared": True,
        "payload": {"kind": "tag", "mode": "custom", "job": str(job)},
    }
    assert c.post(path, params={**scope, "equipment_id": "turbine-1"}, json=body).status_code == 404
    response = c.post(path, params=scope, json=body)
    assert response.status_code == 201
    assert response.json()["payload"]["points"] == [[1767225600000, 7.5]]
    login(c, "operator")
    assert c.post(path, params=scope, json=body).status_code == 404
    assert len(c.get(path, params=scope).json()["items"]) == 1
    with connect() as db:
        db.execute("UPDATE sw_artifact SET status='withdrawn' WHERE id=%s", (artifact,))
    assert c.get(path, params=scope).json()["items"] == []
