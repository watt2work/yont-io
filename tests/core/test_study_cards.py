import io
import zipfile
from uuid import uuid4

import pytest
from yont_io import study_worker
from yont_io.db import connect
from yont_io.study_archives import RejectedArchive, ScannerUnavailable, inspect_archive
from yont_io.study_preview import workspace

API = "/api/v1"
SITE = {"site_id": "hes-a"}


def zipped(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, value in files.items():
            archive.writestr(name, value)
    return stream.getvalue()


def attach(client, filename, raw):
    ident = str(uuid4())
    response = client.put(API + "/feedback/blobs/" + ident, params={**SITE, "filename": filename}, content=raw)
    assert response.status_code == 200, response.text
    return ident


def submit(client, kind, attachments):
    body = {**SITE, "kind": kind, "module": "artifacts", "title": "Draft load curve", "description": "Study",
            "blob_ids": attachments, "equipment_id": "generator-1", "id": str(uuid4())}
    for _ in range(2):
        assert client.post(API + "/feedback", json=body).status_code == 201
    return body


@pytest.fixture(autouse=True)
def manual_worker(monkeypatch):
    async def wait(stop):
        await stop.wait()
    monkeypatch.setattr(study_worker, "run", wait)


def test_gate_retry_and_attachment_lifecycle(installation, login, monkeypatch):
    c = installation
    login(c, "operator")
    a = attach(c, "example.zip", zipped({"index.html": "<h1>Study</h1>"}))
    b = attach(c, "alert.zip", zipped({"notice.txt": "simulated scan verdict"}))
    empty = attach(c, "empty.zip", zipped({}))
    bug = attach(c, "bug.zip", zipped({"notes.txt": "private bug report"}))
    submit(c, "bug", [bug])
    source = submit(c, "artifacts", [a, b, empty])
    endpoint = API + "/artifact-cards"
    feedback = API + "/feedback/" + source["id"]
    assert c.get(endpoint, params=SITE).json() == {"cards": []}
    assert c.get(feedback + "/blobs/" + a).status_code == 409

    def scanner(raw, files):
        if "notice.txt" in files:
            raise RejectedArchive("detection")
        raise ScannerUnavailable

    monkeypatch.setattr(study_worker, "scan_archive", scanner)
    while study_worker.process_next():
        pass
    verdicts = {obj["id"]: (obj["scan_state"], obj["scan_reason"]) for obj in c.get(feedback).json()["blobs"]}
    assert verdicts == {a: ("pending", "scanner"), b: ("rejected", "detection"), empty: ("rejected", "empty")}
    for ident in (a, b, empty, bug):
        assert c.get(endpoint + "/" + ident + "/workspace", params=SITE).status_code == 404
    monkeypatch.setattr(study_worker, "scan_archive", lambda raw, files: None)
    with connect() as db:
        db.execute("UPDATE sw_study_scan SET attempted_at=now()-interval '3 minutes' WHERE id=%s", (a,))
    assert study_worker.process_next() and not study_worker.process_next()
    assert [item["id"] for item in c.get(endpoint, params=SITE).json()["cards"]] == [a]
    assert c.get(feedback + "/blobs/" + a).status_code == 200
    assert c.get(feedback + "/blobs/" + b).status_code == 409
    assert c.get(endpoint + "/" + a + "/workspace", params=SITE).json()["document"] == "<h1>Study</h1>"
    edit = {**source, "kind": "question", "revision": 1}
    assert c.put(feedback, json=edit).status_code == 200
    assert c.get(feedback + "/blobs/" + b).status_code == 409
    assert c.get(endpoint, params=SITE).json()["cards"] == []
    assert c.get(endpoint + "/" + a + "/workspace", params=SITE).status_code == 404
    assert c.put(feedback, json={**edit, "revision": 2, "kind": "artifacts", "blob_ids": [b]}).status_code == 200
    assert c.get(endpoint, params=SITE).json()["cards"] == []


def test_card_access_admin_controls_and_personal_reactions(installation, login, monkeypatch):
    c = installation
    login(c, "operator")
    ids = [attach(c, n + ".zip", zipped({"README.md": n})) for n in ("first", "second")]
    submit(c, "artifacts", ids)
    monkeypatch.setattr(study_worker, "scan_archive", lambda raw, files: None)
    assert study_worker.process_next() and study_worker.process_next() and not study_worker.process_next()
    endpoint = API + "/artifact-cards"
    item = endpoint + "/" + ids[0]
    assert len(c.get(endpoint, params=SITE).json()["cards"]) == 2
    assert c.get(item, params={"site_id": "hes-b"}).status_code == 403
    draft = dict(revision=1, category="Energy", icon="bolt", description="Example", labels=["Load"],
                 contributors=["operator"], card_color=None, accent_color="#234567")
    assert c.put(item, params=SITE, json=draft).status_code == 403
    for kind in ("like", "favorite", "like"):
        mine = c.put(item + "/reactions/" + kind, params=SITE, json={"selected": True}).json()["card"]
    assert mine["liked"] and mine["like_count"] == 1 and mine["favorite"]
    login(c, "engineer")
    saved = c.put(item, params=SITE, json=draft).json()["card"]
    assert saved["category"] == "Energy" and not saved["favorite"] and not saved["liked"] and saved["like_count"] == 1
    assert c.put(item, params=SITE, json={**draft, "category": "stale"}).status_code == 409
    assert c.put(item + "/visibility", params=SITE, json={"active": False, "revision": 2}).status_code == 200
    login(c, "operator")
    assert c.get(item + "/workspace", params=SITE).status_code == 404
    assert c.put(item + "/reactions/favorite", params=SITE, json={"selected": True}).status_code == 404
    login(c, "engineer")
    assert c.put(item + "/visibility", params=SITE, json={"active": True, "revision": 3}).status_code == 200
    login(c, "operator")
    assert c.get(item, params=SITE).json()["card"]["favorite"]
    assert not c.put(item + "/reactions/favorite", params=SITE, json={"selected": False}).json()["card"]["favorite"]
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['other'] WHERE subject='operator'")
    assert c.get(endpoint, params=SITE).json()["cards"] == []
    assert c.get(item + "/workspace", params=SITE).status_code == 404


def test_archive_inspection_and_offline_resources():
    raw = zipped({"study/index.html": '<link rel="stylesheet" href="style/main.css"><script src="main.js"></script>',
                  "study/main.js": "document.title='Study'", "study/style/main.css": 'body{color:green}',
                  "study/notes.md": "# Model assumptions"})
    assert len(inspect_archive(raw)) == 4
    page = workspace(raw)
    assert page["name"] == "study/index.html"
    assert "data:text/javascript;base64," in page["document"] and "data:text/css;base64," in page["document"]
    assert workspace(raw, "study/notes.md")["source"] == "# Model assumptions"
    dotted = zipped({"./": "", "./study/index.html": '<script src="main.js"></script>', "./study/main.js": "void 0"})
    assert "study/index.html" in inspect_archive(dotted)
    assert "data:text/javascript;base64," in workspace(dotted)["document"]
    for invalid in (b"not a zip", zipped({}), zipped({"doc.md": "a", "DOC.md": "b"})):
        with pytest.raises(RejectedArchive):
            inspect_archive(invalid)
