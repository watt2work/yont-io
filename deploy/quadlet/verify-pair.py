#!/usr/bin/env python3
"""Check both actual Caddy front doors, their sessions and application network isolation."""

import argparse
import http.cookiejar
import json
import subprocess
import urllib.error
import urllib.request
from pathlib import Path


def local(endpoint, opener, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(endpoint, data=data, headers={"Content-Type": "application/json"})
    with opener.open(request, timeout=10) as result:
        return json.load(result)


def details(path):
    config = json.loads(path.read_text())
    credentials = json.loads((path.parent / "private/credentials.json").read_text())
    site, instance, port = config["site"], config["instance"], config["port"]
    base = f"http://127.0.0.1:{port}"
    cookies = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies))
    assert local(base + "/health/ready", opener)["status"] == "ready"
    local(base + "/api/v1/session/login", opener, {"username": "operator", "password": credentials["operator"]})
    session = local(base + "/api/v1/session", opener)
    assert not session["synthetic"] and session["site_id"] is None and not session["sites"]
    assert local(base + "/api/v1/assets", opener)["assets"] == []
    app = instance + "-portal"
    inspect = json.loads(subprocess.check_output(["podman", "inspect", app]))[0]
    assert inspect["Image"].removeprefix("sha256:") == config["app_image_id"]
    connected = set(inspect["NetworkSettings"]["Networks"])
    assert connected == {instance + "-" + suffix for suffix in ("data", "audit", "portal")}
    for network in connected:
        attributes = json.loads(subprocess.check_output(["podman", "network", "inspect", network]))[0]
        assert attributes.get("internal") is True
    routes = subprocess.check_output(["podman", "exec", app, "cat", "/proc/net/route"], text=True)
    assert all(line.split()[1] != "00000000" for line in routes.splitlines()[1:] if line.split())
    volumes = {}
    for suffix in ("historian", "journal"):
        service = json.loads(subprocess.check_output(["podman", "inspect", instance + "-" + suffix]))[0]
        storage = next(m["Name"] for m in service["Mounts"] if m["Destination"] == "/var/lib/postgresql/data")
        assert storage == instance + "-" + suffix
        volumes[suffix] = storage
    return ({"configuration": config, "origin": base, "networks": sorted(connected),
             "volumes": volumes, "cookie_name": next(iter(cookies)).name}, opener)


def denied(endpoint, opener, expected):
    try:
        local(endpoint, opener)
    except urllib.error.HTTPError as exc:
        assert exc.code == expected
    else:
        raise AssertionError(f"Expected HTTP {expected} for protected route")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("a", type=Path)
    parser.add_argument("b", type=Path)
    args = parser.parse_args()
    ((alpha, browser_a), (beta, browser_b)) = [details(path) for path in (args.a, args.b)]
    results = [alpha, beta]
    a, b = (result["configuration"] for result in results)
    assert a["app_image_id"] == b["app_image_id"]
    assert a["instance"] != b["instance"] and a["site"] != b["site"] and a["port"] != b["port"]
    assert set(results[0]["networks"]).isdisjoint(results[1]["networks"])
    assert results[0]["cookie_name"] != results[1]["cookie_name"]
    denied(beta["origin"] + "/api/v1/session", browser_a, 401)
    denied(alpha["origin"] + "/api/v1/session", browser_b, 401)
    denied(alpha["origin"] + "/api/v1/assets?site_id=" + b["site"], browser_a, 403)
    denied(beta["origin"] + "/api/v1/assets?site_id=" + a["site"], browser_b, 403)
    print(json.dumps({"status": "healthy", "cross_session": "401 in both directions",
                      "cross_site": "403 in both directions", "instances": results}, indent=2))


if __name__ == "__main__":
    main()
