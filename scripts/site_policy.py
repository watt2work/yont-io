"""Offline checks for files entering the self-hosted distribution. No network or demo checkout required."""
import hashlib
import json
import re
from pathlib import Path

# Previously public example inputs must also be recognised if renamed.
REMOVED = {
    "6e6f30d2fc0c21822321b9d5e6496fcd9448ee48e14540c8bbbccf613df6bbed",
    "5484f378a7bea2ec0d25a3c30421b910c74f6a724f0834e0d0ace8036bb514af",
    "23d627e86b44bab9b49839c3cb6b5f16ee05a4b71e39af314d14284d9ea88b7d",
    "e1f6f8659b4e0b752af0e2cc2381a61776b180278b3bb6dcffe31559b5befbc5",
    "3d66b15e5cc3c1ce38edb0550cc274f9e1f863ae6f9aac5f9d71e23647eed7b9",
    "34399b1b11b96192345af5f9745e4b5d9f036640c953bb905d46475ed5f4b5db",
    "f73c9e0fbf287c504a7f982e4369bab1cb38bb5493485420f4a3a5422e9491dd",
    "e5fc8266a873bbc1061f3413eaf7b7e6d4d341dd8c092a1afdf2837bbca3f28e",
}
DENIED_DIRECTORIES = (
    "ops/demo/", "web/src/santralpilot/", "web/src/artifacts/scenarios/", "web/dev-mock/",
    "web/public/case-images/", "web/public/videos/", "web/public/scenes/", "web/public/plants/",
    "scripts/santralpilot/", "server/yont_io/case_library/", "server/yont_io/cfb_data/",
)
DENIED = {
    "web/vite.mock.config.ts", "web/scenes/powerhouse-r1.blend", "compose.fleet.yaml", "compose.prod.yml", "scripts/fleet-demo", "web/vite.synthetic.config.ts",
    "server/yont_io/demo_seed.py", "server/yont_io/decision_cases.py", "server/yont_io/decision_relay.py",
    "server/yont_io/santralpilot.py", "web/src/artifacts/hydro-exercises.ts", "web/src/artifacts/HydroExercises.vue",
    "web/src/artifacts/TechnologyCases.vue", "web/src/login/SantralPilotFilm.vue",
    "plants/hes/dam.py", "plants/hes/yesilirmak.py",
}
# Reviewed configuration and public reference data, never arbitrary payload directories.
ALLOWED_DATA = {
    "core-release.json",
    "models/catalog.json",
    "plants/viewer/package-lock.json",
    "plants/viewer/package.json",
    "plants/viewer/static/commands.json",
    "releases/continuity-pilot.json",
    "server/yont_io/admin_prices.json",
    "server/yont_io/hydro_data/bench-provenance.json",
    "server/yont_io/hydro_data/kaplan_quality.csv",
    "server/yont_io/hydro_data/uci447-cycle-features.csv",
    "web/edition.json",
    "web/package-lock.json",
    "web/package.json",
    "web/public/maps/fleet-labels.json",
    "web/public/maps/fleet-world.geojson",
    "web/public/maps/turkey-provinces.geojson",
    "web/public/maps/world.geojson",
    "web/src/plants/hydro/reference.json",
    "web/src/plants/solar/reference.json",
    "web/src/plants/thermal/profile.json",
    "web/src/plants/wind/reference.json",
    "web/src/topology/catalog.json",
    "web/topology-inputs.json",
    "web/tsconfig.json",
}
DATA = {".json", ".geojson", ".csv", ".tsv", ".jsonl", ".ndjson", ".db", ".sqlite", ".sqlite3", ".parquet",
        ".arrow", ".feather", ".npy", ".npz", ".pkl", ".pickle", ".dump", ".bak", ".log", ".zip", ".gz",
        ".json5", ".avro", ".h5", ".hdf5", ".sql.gz", ".bz2", ".rar", ".duckdb", ".blend",
        ".tar", ".tgz", ".xz", ".zst", ".7z", ".xls", ".xlsx", ".pem", ".key", ".bin", ".mp4"}
# Detect the fleet and inline training/telemetry even in otherwise eligible source files.
FLEET = re.compile(
    r"\bdemo-(?:hes|res|ges|termik|bess|jes)\b|ye[şs][iı]l[iı]rmak[ _-]+(?:hes|dam)|"
    r"ged[iı]z[ _-]+jes|ege[ _-]+res\b|konya[ _-]+ges|trakya[ _-]+termik|[iı][çc][ _-]+anadolu[ _-]+bess|"
    r"\b(?:PV[-]STRING|HYD[-]RACK|WIND[-]WAKE)\b", re.I,
)
PAYLOAD_KEYS = (
    {"rows", "inputs", "labels"},
    {"signals", "cycleS", "stepS"},
    {"case_id", "packet_id", "next_check", "decision"},
    {"key", "question", "readings", "check"},
    {"fields", "assumption", "question", "solve"},
    {"evidence_revision", "atFit", "observations"},
)
FLEET_KEYS = {"coordinates", "commissioned", "technology", "units", "attributes"}
CATALOG = re.compile(r"export\s+const\s+cases\s*=\s*technologies\.flatMap\(")
FIELD = re.compile(r"""\b(""" + "|".join(sorted(FLEET_KEYS.union(*PAYLOAD_KEYS))) + r""")\b["']?\s*:""")
REPLAY = re.compile(r"def\s+replay_package\s*\(")
# Physics references, geography and public research tables are immutable until explicitly reviewed.
PINNED = {
    "server/yont_io/hydro_data/kaplan_quality.csv": "6e299558e29432460b1d3164c4de64e458781ba28b0f14c551c8bc5a11d00d44",
    "server/yont_io/hydro_data/uci447-cycle-features.csv": "c876fa001a87292ff1bb98635eb8afb82c55c60baf2084f9128402b78f301cdc",
    "web/public/maps/fleet-labels.json": "87ab37953ca9872bfddbd1368ce3bca8593aef5593070a6b952175a2de2be85b",
    "web/public/maps/fleet-world.geojson": "802c2b2f2d9879231af06f39e09d9c2ca17712f7341a3d032be4d68a3672d017",
    "web/public/maps/turkey-provinces.geojson": "f4503d52717b94ede7048e77635e755eabd6ee35bbb93dc6bb3d089d2fa89396",
    "web/public/maps/world.geojson": "e4578a878f5be98ca4b5796a750bb976e76d27ac8260058fa5cc44fe30143b27",
    "web/src/plants/hydro/reference.json": "524c0f6df410db3922dcf5cec83f3c79bb3ca623fb509c30ccdaa99185e3722c",
    "web/src/plants/solar/reference.json": "1946af78511678df56529a0d61ed7a6452df91a6af63f0e402720f9a5adbd2a9",
    "web/src/plants/thermal/profile.json": "8da0b46370df9d4f13fc9784c508b9c812c278dba29c52e281e0bfa66bfb5d50",
    "web/src/plants/wind/reference.json": "2f8daf028876b516b947844999d4d2c2773437519d4d7fea579749b08f5cc579",
}


ASSETS = {path: digest for digest, path in (
    line.split("  ", 1) for line in Path(__file__).with_name("site-assets.sha256").read_text().splitlines()
)}


def reject(name):
    # Never print file contents to a public CI log.
    raise SystemExit(f"Forbidden site payload or path: {name!r}")


def check_path(name, edition_only=()):
    path = Path(name)
    lower = name.lower()
    if (FLEET.search(name) or path.is_absolute() or ".." in path.parts or "\\" in name or name in edition_only
            or lower in DENIED_LOWER or lower.startswith(DENIED_DIRECTORIES)
            or any(part.lower().startswith(".env") and part.lower() not in (".env.example", ".env.sample")
                   for part in path.parts)
            or path.name.lower() in {"demo_seed.py", "reviewsamples.json", "caseevidence.v1.json"}
            or lower.endswith("_traces.json")
            or (path.suffix.lower() in DATA and name not in ALLOWED_DATA)):
        reject(name)


DENIED_LOWER = {name.lower() for name in DENIED}


def check_bytes(name, raw):
    digest = hashlib.sha256(raw).hexdigest()
    if digest in REMOVED or (name in PINNED and digest != PINNED[name]):
        reject(name)
    if name == "web/edition.json":
        value = json.loads(raw)
        if value != {"demo": False} or value["demo"] is not False:
            reject(name)
    if name in ASSETS:
        if digest != ASSETS[name]:
            reject(name)
        return
    if b"\x00" in raw:
        reject(name)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        reject(name)
    if FLEET.search(text):
        reject(name)
    # A renamed or re-serialized case can be embedded in a source file, even as a quoted JSON string.
    source = text.replace(r'\"', '"').replace(r"\'", "'")
    keys = set(FIELD.findall(source))
    if any(required <= keys for required in PAYLOAD_KEYS) or CATALOG.search(text):
        reject(name)
    # The minified portal also names generic asset fields in unrelated modules. Look for one record.
    if FLEET_KEYS <= keys:
        last = {}
        for match in FIELD.finditer(source):
            if match[1] in FLEET_KEYS:
                last[match[1]] = match.start()
                if len(last) == len(FLEET_KEYS) and match.start() - min(last.values()) < 16384:
                    reject(name)
    if REPLAY.search(text) and "latitude" in text and "longitude" in text:
        reject(name)


def edition_paths():
    return {name for name in Path(__file__).with_name("edition-paths.txt").read_text().splitlines()
            if name and not name.startswith("#")}


def private_paths():
    # A site supplies its own adapter implementations without importing any hosted modules.
    return edition_paths() - {
        "web/src/editionViews.ts", "web/src/i18n/editionMessages.ts", "web/src/plants/editionEntries.ts",
        "web/src/atlas/editionSites.ts", "web/src/plants/storage/layers/3-calc/index.ts",
    }


def check_files(root, names, edition_only=()):
    for name in names:
        check_path(name, edition_only)
        path = root / name
        if path.resolve() != path or not path.is_file():
            raise SystemExit(f"Missing or linked core file: {name}")
        check_bytes(name, path.read_bytes())
