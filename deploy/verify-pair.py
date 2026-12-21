"""Compare two running application images, installation storage and independent authentication."""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import httpx

root = Path(__file__).resolve().parents[1]
docker = shutil.which("docker") or "/Applications/Docker.app/Contents/Resources/bin/docker"
plans = []
for n in ("a", "b"):
    base = root / ".local" / ("installed-" + n)
    cfg = dict(line.split("=", 1) for line in (base / "compose.env").read_text().splitlines())
    cfg = {k: v.strip('"') for k, v in cfg.items()}
    name = "yont-io-installed-" + n
    container = json.loads(subprocess.check_output([docker, "inspect", name + "-portal-1"]))[0]
    nets = list(container["NetworkSettings"]["Networks"])
    assert all(
        json.loads(subprocess.check_output([docker, "network", "inspect", network]))[0]["Internal"]
        for network in nets
    )
    with httpx.Client(base_url="http://127.0.0.1:" + cfg["PORT"], timeout=10) as c:
        assert c.get("/health/ready").status_code == 200
        assert c.get("/scenes/powerhouse-r1.glb").status_code == 401
        login = c.post(
            "/api/v1/session/login", json={"username": "operator", "password": cfg["OPERATOR_PASSWORD"]}
        )
        login.raise_for_status()
        session = c.get("/api/v1/session").json()
        assert session["sites"] == ["hes-" + n]
        assert c.get("/scenes/powerhouse-r1.glb").content.startswith(b"glTF")
        values = c.post(
            "/api/v1/series/query",
            json={"site_id": "hes-" + n, "equipment_id": "generator-1", "signal": "active_power"},
        ).json()["samples"]
        assert {r["source"] for r in values} == {"pg-report", "opcua-report"} and all(
            r["normalized_value"] == 48 for r in values
        )
        assert (
            c.get("/api/v1/assets", params={"site_id": "hes-" + ("b" if n == "a" else "a")}).status_code
            == 403
        )
        cookies = dict(c.cookies)
    mounts = []
    for node in ("historian", "journal"):
        info = json.loads(subprocess.check_output([docker, "inspect", name + "-" + node + "-1"]))[0]
        mounts.extend(m["Name"] for m in info["Mounts"] if m["Type"] == "volume")
    plans.append(
        {
            "port": cfg["PORT"],
            "tenant": name,
            "image": container["Image"],
            "volumes": mounts,
            "cookie": cookies,
            "public_key": hashlib.sha256((base / "keys/release.pub").read_bytes()).hexdigest(),
        }
    )
for a, b in ((plans[0], plans[1]), (plans[1], plans[0])):
    assert a["image"] == b["image"] and a["public_key"] != b["public_key"]
    assert set(a["volumes"]).isdisjoint(b["volumes"])
    cookie = next(iter(b["cookie"]))
    with httpx.Client(
        base_url="http://127.0.0.1:" + b["port"], cookies={cookie: next(iter(a["cookie"].values()))}
    ) as c:
        assert c.get("/api/v1/session").status_code == 401
        assert c.get("/scenes/powerhouse-r1.glb").status_code == 401
for row in plans:
    del row["cookie"]
evidence = {
    "installations": plans,
    "cross_cookie_http": 401,
    "cross_site_http": 403,
    "private_scene_without_session": 401,
    "internet_egress": "all three Docker networks internal on both deployments",
    "scoped_scene_format": "glTF",
    "power_mw": 48,
}
dest = root / ".local/evidence/installation-pair.json"
dest.write_text(json.dumps(evidence, indent=2) + "\n")
print(json.dumps({k: v for k, v in evidence.items() if k != "installations"}))
