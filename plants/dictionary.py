# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = []
# ///
"""Load a simulated plant's signal catalog into yont.io's dictionary as signal definitions.

The catalog says what every signal means: kind (measured, derived, state), unit, Turkish and
English description, normal operating range, derivation and state codes. After loading, an
agent reads it from yont.io (`GET /api/v1/dictionary`) like any other dictionary entry.

    set -a; . ops/.local/app.env; set +a
    uv run --script plants/dictionary.py --site hes-a --api http://127.0.0.1:58100

The loader signs in as the pilot `engineer` account (fde role) with YONT_IO_ENGINEER_PASSWORD. It
is idempotent: a definition that already matches is skipped, a changed one gets the next
revision, so earlier answers stay reproducible with `known_at`.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from plants.sites import SITES, make_plant, plant_type  # noqa: E402

COMPARED = (
    "kind",
    "unit",
    "description_tr",
    "description_en",
    "normal_low",
    "normal_high",
    "derivation",
    "states",
    "document",
)
VALID_FROM = "2020-01-01T00:00:00+00:00"  # same origin as the seeded sensor dictionary


def definitions(site: str, valid_from: str = VALID_FROM) -> list[dict]:
    """One signal definition per catalog entry, shaped for POST /dictionary/signals."""
    plant = make_plant(site, datetime.now(UTC), 0)
    document = f"plants/{plant_type(site)}/model.py#catalog ({site})"
    out = []
    for spec in plant.catalog():
        d = spec.to_dict()
        out.append(
            {
                "site_id": site,
                "equipment_id": d.pop("equipment_id"),
                "signal": d.pop("signal"),
                "kind": d["kind"],
                "unit": d["unit"],
                "description_tr": d["description_tr"],
                "description_en": d["description_en"],
                "normal_low": d.get("normal_low"),
                "normal_high": d.get("normal_high"),
                "derivation": d.get("derivation"),
                "states": d.get("states"),
                "document": document,
                "valid_from": valid_from,
            }
        )
    return out


def plan(current: dict[tuple[str, str], dict], wanted: list[dict]) -> tuple[list[dict], int]:
    """Definitions to write (with their next revision) and the number already up to date."""
    writes, unchanged = [], 0
    for body in wanted:
        now = current.get((body["equipment_id"], body["signal"]))
        if now and all(now.get(k) == body[k] for k in COMPARED):
            unchanged += 1
            continue
        writes.append(body | {"revision": (now["revision"] if now else 0) + 1})
    return writes, unchanged


class Client:
    def __init__(self, api: str):
        self.api = api.rstrip("/")
        self.cookie = ""

    def call(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.api + "/api/v1" + path, data=data, method=method)
        request.add_header("Content-Type", "application/json")
        if self.cookie:
            request.add_header("Cookie", self.cookie)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                cookies = response.headers.get_all("Set-Cookie") or []
                if cookies:
                    self.cookie = "; ".join(c.split(";", 1)[0] for c in cookies)
                return json.loads(response.read() or b"null")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:300]
            raise SystemExit(f"{method} {path} failed: {exc.code} {detail}") from None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--site", choices=SITES, default=os.getenv("YONT_IO_SITE_ID", "hes-a"))
    parser.add_argument("--api", default="http://127.0.0.1:58100")
    parser.add_argument("--user", default="engineer")
    parser.add_argument("--password-env", default="YONT_IO_ENGINEER_PASSWORD")
    parser.add_argument("--dry-run", action="store_true", help="show what would change, write nothing")
    args = parser.parse_args(argv)

    password = os.environ.get(args.password_env)
    if not password:
        raise SystemExit(f"{args.password_env} is not set; load ops/.local/app.env first")
    client = Client(args.api)
    client.call("POST", "/session/login", {"username": args.user, "password": password})

    wanted = definitions(args.site)
    current = {}
    for equipment in sorted({d["equipment_id"] for d in wanted}):
        query = urlencode({"site_id": args.site, "equipment_id": equipment})
        for row in client.call("GET", "/dictionary?" + query).get("signals", []):
            current[(equipment, row["signal"])] = row
    writes, unchanged = plan(current, wanted)
    for body in writes:
        action = "new" if body["revision"] == 1 else f"revision {body['revision']}"
        print(f"{body['equipment_id']}/{body['signal']}: {action}", file=sys.stderr)
        if not args.dry_run:
            client.call("POST", "/dictionary/signals", body)
    verb = "would write" if args.dry_run else "wrote"
    print(f"{args.site}: {verb} {len(writes)}, unchanged {unchanged}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
