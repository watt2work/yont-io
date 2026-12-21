"""Verify operator feedback, a private Forgejo commit and its signed delivery on the full pilot."""

import argparse
import base64
import json
import os
import secrets
import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--api", default="http://127.0.0.1:15880")
parser.add_argument("--forge", default="http://127.0.0.1:15873")
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--state", type=Path, default=Path("ops/.local/full-portal"))
parser.add_argument("--engine", default="docker")
parser.add_argument("--connection")
parser.add_argument("--container", default="yont-io-forge-pilot-forge-1")
parser.add_argument("--webhook-url")
opt = parser.parse_args()
state = opt.state
state.mkdir(mode=0o700, parents=True, exist_ok=True)
pw = state / "forgejo-account.secret"
if not pw.exists():
    with os.fdopen(os.open(pw, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
        f.write(secrets.token_hex(32))
engine = shutil.which(opt.engine)
if not engine and opt.engine == "docker":
    engine = "/Applications/Docker.app/Contents/Resources/bin/docker"
if not engine:
    parser.error(f"Container engine {opt.engine} is unavailable")
engine_command = [engine] + (["--connection", opt.connection] if opt.connection else [])
repo = "yont-io-fde/pilot-change"
forge = httpx.Client(base_url=opt.forge + "/api/v1", auth=("yont-io-fde", pw.read_text()), trust_env=False)
portal = httpx.Client(base_url=opt.api + "/api/v1", trust_env=False)
if forge.get("user").status_code == 401:
    env = dict(os.environ, YONT_IO_FIXTURE_PASSWORD=pw.read_text())
    subprocess.run(
        [
            *engine_command,
            "exec",
            "-e",
            "YONT_IO_FIXTURE_PASSWORD",
            opt.container,
            "sh",
            "-ec",
            'forgejo -c /var/lib/gitea/custom/conf/app.ini admin user create --username yont-io-fde --password "$YONT_IO_FIXTURE_PASSWORD" --email fde@yont-io.test --must-change-password=false',
        ],
        env=env,
        check=True,
        stdout=subprocess.DEVNULL,
    )
forge.get("user").raise_for_status()
api = "repos/" + repo
if forge.get(api).status_code == 404:
    forge.post(
        "user/repos",
        json={"name": "pilot-change", "private": True, "auto_init": True, "default_branch": "main"},
    ).raise_for_status()
assert forge.get(api).raise_for_status().json()["private"]
config = {
    "type": "forgejo",
    "active": True,
    "events": ["push", "release", "workflow_run"],
    "config": {
        "url": opt.webhook_url
        or opt.api.replace("127.0.0.1", "host.docker.internal") + "/api/v1/integrations/forgejo",
        "content_type": "json",
        "secret": os.getenv("YONT_IO_FORGE_WEBHOOK_SECRET") or (state / "forgejo.secret").read_text().strip(),
    },
}
hooks = forge.get(api + "/hooks").raise_for_status().json()
existing = next((h for h in hooks if h["config"]["url"] == config["config"]["url"]), None)
if existing:
    forge.patch(api + "/hooks/" + str(existing["id"]), json=config).raise_for_status()
else:
    forge.post(api + "/hooks", json=config).raise_for_status()


def login(user):
    pwvar = "YONT_IO_ENGINEER_PASSWORD" if user == "engineer" else "YONT_IO_PILOT_PASSWORD"
    portal.post("session/login", json={"username": user, "password": os.environ[pwvar]}).raise_for_status()


login("operator")
fid = (
    portal.post(
        "feedback",
        json={
            "title": "Sentetik ölçüm birimi için FDE doğrulaması",
            "description": "Kurum içi depo üzerinden pilot kabulü",
            "kind": "suggestion",
            "site_id": "hes-a",
            "equipment_id": "generator-1",
        },
    )
    .raise_for_status()
    .json()["id"]
)
login("engineer")
portal.patch("feedback/" + fid, json={"status": "accepted"}).raise_for_status()
sid = (
    portal.post(
        "admin/development/sessions",
        json={
            "tool": "local",
            "task": "Birim dönüştürme sözleşmesini doğrula",
            "branch": "main",
            "feedback_id": fid,
        },
    )
    .raise_for_status()
    .json()["id"]
)
code = "def megawatts(kw):\n    return kw / 1000\n\nassert megawatts(48000) == 48\n"
path = "changes/" + fid + ".py"
push = (
    forge.post(
        api + "/contents/" + path,
        json={
            "content": base64.b64encode(code.encode()).decode(),
            "message": "Verify kW to MW conversion\n\nYONT-IO-Feedback: " + fid,
            "branch": "main",
        },
    )
    .raise_for_status()
    .json()
)
sha = push["commit"]["sha"]


def feedback():
    return next(r for r in portal.get("feedback").raise_for_status().json()["items"] if r["id"] == fid)


for _ in range(100):
    item = feedback()
    if item["change_ref"] == sha and item["status"] == "in_progress":
        break
    time.sleep(0.4)
else:
    raise RuntimeError("Signed Forgejo push did not advance feedback " + fid)
session = next(
    r for r in portal.get("admin/development").raise_for_status().json()["items"] if r["id"] == sid
)
assert session["change_ref"] == sha and session["feedback_id"] == fid
# Execute only the locally authored source, byte-identical to the private commit.
actual = base64.b64decode(
    forge.get(api + "/contents/" + path, params={"ref": sha}).raise_for_status().json()["content"]
)
assert actual == code.encode()
subprocess.run([os.sys.executable, "-I", "-"], input=actual, check=True, timeout=10)
portal.patch(
    "feedback/" + fid, json={"status": "tested", "change_ref": sha, "test_ref": "local-python-assert/" + sha}
).raise_for_status()
tag = "pilot-" + fid[:12]
release = (
    forge.post(
        api + "/releases",
        json={
            "tag_name": tag,
            "target_commitish": sha,
            "name": "Synthetic pilot validation",
            "body": "YONT-IO-Feedback: " + fid,
        },
    )
    .raise_for_status()
    .json()
)
for _ in range(80):
    item = feedback()
    if item["status"] == "released" and item["release_ref"] == tag:
        break
    time.sleep(0.4)
else:
    raise RuntimeError("Forgejo release did not advance tested feedback " + fid)
rolled = (
    portal.patch(
        "feedback/" + fid, json={"status": "rolled_back", "resolution": "Sentetik geri alma provası"}
    )
    .raise_for_status()
    .json()
)
assert rolled["status"] == "rolled_back"
evidence = {
    "utc": datetime.now(UTC).isoformat(),
    "forgejo": forge.get("version").json()["version"],
    "repo_private": True,
    "feedback_id": fid,
    "session_linked": True,
    "forgejo_commit": sha,
    "change_webhook_observed": True,
    "test": "locally executed exact committed source assertion",
    "release_webhook_observed": True,
    "forgejo_release": release["id"],
    "tag": tag,
    "final_feedback_state": rolled["status"],
}
opt.output.parent.mkdir(exist_ok=True, parents=True)
opt.output.write_text(json.dumps(evidence, indent=2) + "\n")
print(json.dumps(evidence))
