"""Run the synthetic fleet on loopback with a shared session and an isolated API for each facility."""
import argparse
import fcntl
import json
import math
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server"))
import hosted  # noqa: E402
from event_rules import install_demo_events, install_storage_events  # noqa: E402
import storage  # noqa: E402
import transformer  # noqa: E402
from solar import BATTERY_SIGNALS, PV_SIGNALS, rack_reading, solar_readings  # noqa: E402
from wind import SENSORS as WIND_SENSORS  # noqa: E402
from wind import turbine_readings  # noqa: E402
from ege_res import LIVE as EGE_RES, SITE as EGE_RES_SITE, signals as ege_res_signals  # noqa: E402
from hydro import SENSORS as HYDRO_SENSORS, hydro_readings, install_hydro_tags  # noqa: E402
from yesilirmak import LIVE as YESILIRMAK, SIGNALS as YESILIRMAK_SIGNALS, SITE as YESILIRMAK_SITE  # noqa: E402
from thermal import PROFILE as THERMAL_PROFILE, process_readings  # noqa: E402
from geothermal import LIVE as GEOTHERMAL, SIGNALS as GEOTHERMAL_SIGNALS  # noqa: E402
from yont_io.model_runtime import demo_code_model, server_args  # noqa: E402

FLEET = json.loads(Path(__file__).with_name("fleet.json").read_text())
# Seconds between synthetic ticks. The map treats a sample older than 60 s as not live (web/src/fleetMap.ts),
# so the value is capped at 30 s. 15 s is a third of the former 5 s ingest load.
# The Yeşilırmak plant model (plants/hes) feeds demo-hes only with YONT_IO_YESILIRMAK_PLANT=1. The hydro
# monitor's C01/C02 reference models were fitted on the reference generator, which stays the default.
YESILIRMAK_PLANT = os.environ.get("YONT_IO_YESILIRMAK_PLANT") == "1"
PERIOD = min(30, max(1, int(os.environ.get("YONT_IO_FLEET_PERIOD") or 15)))
CYCLE = 1800
SOURCE = "fleet-demo"
WORK = Path(os.environ.get("YONT_IO_FLEET_WORK", ROOT / ".local/fleet-demo"))


def unit_signals(unit, site):
    if unit.get("attributes", {}).get("plants_model") == THERMAL_PROFILE["id"]:
        return list(THERMAL_PROFILE["sensors"])
    if unit["kind"] == "transformer":
        return [name for name, _ in transformer.SIGNALS]  # the transformer twin's traces
    if unit["kind"] == "battery":
        if site["technology"] == "storage":
            return [*(name for name, _ in storage.SIGNALS), *storage.DAILY_SIGNALS]
        return BATTERY_SIGNALS if site["technology"] == "solar" else ["active_power", "state_of_charge"]
    technology = unit.get("technology", site["technology"])
    if technology == "wind" and site["id"] == EGE_RES_SITE:
        return ege_res_signals(unit["id"])  # the wind-farm model (plants/res/model.py)
    if technology == "wind":
        return ["active_power", *(signal for signal in WIND_SENSORS if signal != "active_power")]
    if technology == "solar":
        return PV_SIGNALS
    if technology == "hydro" and site["id"] == YESILIRMAK_SITE and YESILIRMAK_PLANT:
        return list(YESILIRMAK_SIGNALS)  # the plant model (plants/hes/dam.py)
    if technology == "hydro":
        return list(HYDRO_SENSORS)
    if technology == "geothermal":
        return list(GEOTHERMAL_SIGNALS)  # the plant model (plants/jes/model.py)
    return ["active_power"]


def replayed_signals(unit, site):
    """The channels sent every tick. The storage plant's daily records come once a day and from their own history."""
    return [name for name in unit_signals(unit, site) if name not in storage.DAILY_SIGNALS]


def package(site):
    lon, lat = site["coordinates"]
    units = [{**u, "technology": u.get("technology", site["technology"]), "longitude": lon, "latitude": lat,
              "signals": unit_signals(u, site)}
             for u in site["units"]]
    # A storage plant has no generators; it is rated by the power its batteries deliver. A transformer carries the
    # plant's power and adds nothing to its rating.
    units_rated = [u for u in units if u["kind"] != "transformer"]
    rated = [u for u in units_rated if u["kind"] != "battery"] or units_rated
    plant = {"id": site["id"], "name": site["name"], "kind": "site", "technology": site["technology"],
             "capacity_mw": sum(u["capacity_mw"] for u in rated),
             "longitude": lon, "latitude": lat, "commissioned":site["commissioned"],"attributes":site.get("attributes",{})}
    assets = [plant, *units]
    sources = [{"id": SOURCE, "equipment_ids": [u["id"] for u in units]}]
    if simulator := site.get("cfb_simulator"):
        assets.append({**simulator, "signals": []})
        sources.append({"id": "synthetic-cfb", "equipment_ids": [simulator["id"]]})
    return {"assets": assets, "sources": sources}


def readings(site, tick):
    for unit in site["units"]:
        yield from records(site, unit, unit_readings(site, unit, tick), tick)


def unit_readings(site, unit, tick):
    """What `unit` reports at `tick`, s since the epoch: [(signal, value, unit)]."""
    # A half-hour synthetic day includes both sunlight and darkness. Positive battery power exports to the site.
    phase = math.tau * (tick % CYCLE) / CYCLE
    wave = math.sin(phase)
    if unit["kind"] == "transformer":
        # The station and block transformers replay the transformer twin's traces, its results included.
        return transformer.readings(unit["id"], tick, site["id"])
    capacity = unit["capacity_mw"]
    if unit["kind"] == "battery" and site["technology"] == "storage":
        # The storage plant's blocks replay the BESS twin's traces, operator cases included.
        block = storage_blocks(site).index(unit) + 1
        signals = [*storage.block_readings(block, tick), *storage.daily_readings(block, tick)]
    elif unit["kind"] == "battery":
        power = -capacity * wave
        energy = unit["capacity_mwh"] / 2 - capacity * CYCLE / (math.tau * 3600) * math.cos(phase)
        signals = [("active_power", power, "MW"), ("state_of_charge", 100 * energy / unit["capacity_mwh"], "%")]
        if site["technology"] in {"solar", "storage"}:
            signals.append(rack_reading(power, capacity, phase))
    else:
        factors = {"hydro": .67 + .15 * math.sin(phase + .65),
                   "wind": max(0, .37 + .45 * math.sin(phase * 3 - .8) + .10 * math.cos(phase * 7)),
                   "solar": max(0, wave) * (.87 + .07 * math.cos(phase * 5)),
                   "gas": .81 + .055 * math.cos(phase * 2 - .4)}
        technology = unit.get("technology", site["technology"])
        if technology == "geothermal":
            signals = GEOTHERMAL.readings(tick)  # the plant model, active_power included
        else:
            factor = factors[technology]
            signals = [("active_power", capacity * factor, "MW")]
        if technology == "wind" and site["id"] == EGE_RES_SITE:
            signals = EGE_RES.readings(tick, unit["id"])  # the wind-farm model, active_power included
        elif technology == "wind":
            signals.extend(turbine_readings(factor, phase))
        if technology == "hydro" and site["id"] == YESILIRMAK_SITE and YESILIRMAK_PLANT:
            signals = YESILIRMAK.readings(tick)  # the plant model, active_power included
        elif technology == "hydro":
            signals.extend(hydro_readings(capacity, factor, phase))
        if unit.get("attributes", {}).get("plants_model") == THERMAL_PROFILE["id"]:
            signals.extend(process_readings(factor, capacity, phase))
        if technology == "solar":
            signals.extend(solar_readings(capacity * factor, capacity, phase))
    return signals


def records(site, unit, signals, tick):
    source_time = datetime.fromtimestamp(tick, UTC).isoformat()
    # The storage plant's replayed traces are a new series: they must not collide with its former records.
    epoch = "demo-storage-v1" if site["technology"] == "storage" else "demo-v1"
    for name, value, symbol in signals:
        yield {"site_id": site["id"], "equipment_id": unit["id"], "source": SOURCE, "epoch": epoch,
               "record_id": f"{unit['id']}-{name}-{tick}", "revision": 1, "signal": name,
               "source_time": source_time, "value": round(value, 3) or 0.0, "unit": symbol, "quality": "good"}


def daily_history(site, until):
    """The storage plant's daily records from commissioning up to `until`, s since the epoch."""
    if site["technology"] != "storage":
        return
    for tick in range(storage.DAILY_START, until + 1, storage.DAY):
        for block, unit in enumerate(storage_blocks(site), 1):
            yield from records(site, unit, storage.daily_readings(block, tick), tick)


def storage_blocks(site):
    """The storage plant's battery blocks, in order; its block transformers are units too, but not blocks."""
    return [unit for unit in site["units"] if unit["kind"] == "battery"]


def replay_seconds(site):
    """How far back a facility without history starts: one synthetic day, or the storage plant's whole case schedule,
    so that every case and its alarm are already in its history."""
    return len(storage.SCHEDULE) * CYCLE if site["technology"] == "storage" else CYCLE


def grant_source_units(db, site):
    """Add the facility's units to the demo's own source grant.

    The installer never rewrites an existing source grant, so a hosted facility that gains units
    (Ege RES: one generator to twelve turbines) would have every batch refused with 403. Only the
    demo source is touched, and grants are only added, never removed.
    """
    units = sorted(unit["id"] for unit in site["units"])
    db.execute(
        """UPDATE sw_source SET equipment_ids=ARRAY(
               SELECT DISTINCT e FROM unnest(equipment_ids || %s::text[]) AS e ORDER BY e)
           WHERE site_id=%s AND source_id=%s AND NOT (equipment_ids @> %s::text[])""",
        (units, site["id"], SOURCE, units),
    )


def last_complete_tick(db, site):
    channels = [(unit["id"], name) for unit in site["units"] for name in replayed_signals(unit, site)]
    # An installed demo may already have power history but no history for newer tags.
    # Resume from the least advanced channel. The runner bounds replay to one synthetic day.
    return db.execute("""
        SELECT min(latest.source_time) FROM unnest(%s::text[], %s::text[]) AS c(equipment, signal)
        LEFT JOIN LATERAL (
            SELECT m.source_time FROM measurements m
            WHERE m.site_id=%s AND m.source=%s AND m.equipment_id=c.equipment AND m.signal=c.signal
            ORDER BY m.source_time DESC LIMIT 1
        ) latest ON true HAVING count(latest.source_time) = count(*)
        """, ([equipment for equipment, _ in channels], [name for _, name in channels], site["id"], SOURCE)
    ).fetchone()


def storage_setup(site, data, url, token, key):
    """Send the storage plant's case history and daily records, then install its case limits over them.

    The limits come last: a rule judges only what is stored when it is created, and the live run advances every
    rule past the samples it ingests, so history arriving after the rules would be skipped.

    Runs once per start beside the live run. Any failure is logged and left for the next start: the limits keep
    their seed, and daily records already stored come back as duplicates."""
    try:
        begun = int(time.time()) // PERIOD * PERIOD
        with httpx.Client(timeout=120, trust_env=False) as client:
            # The case schedule before the live run's own synthetic day, so every case's alarm is in the history.
            per_tick = sum(len(unit_signals(unit, site)) for unit in site["units"])
            ticks = list(range(begun - replay_seconds(site), begun - CYCLE, PERIOD))
            step = max(1, 1000 // per_tick)
            for first in range(0, len(ticks), step):
                send(client, url, token, key, [r for tick in ticks[first:first + step] for r in readings(site, tick)])
            history = list(daily_history(site, begun))
            for first in range(0, len(history), 200):
                send(client, url, token, key, history[first:first + 200])
        with psycopg.connect(data) as db:
            install_storage_events(db, site, SOURCE, datetime.fromtimestamp(begun - replay_seconds(site), UTC))
        print(f"{key} storage cases ready ({len(ticks)} replayed ticks, {len(history)} daily records)", flush=True)
    except Exception as exc:  # noqa: BLE001 - a failure here must never stop the portal.
        print(f"{key} storage setup incomplete after {type(exc).__name__}: {exc}", flush=True)


def send(client, url, token, key, rows, live=False):
    """Post records to a facility's ingest API; every record must be accepted or already there."""
    reply = client.post(url + "/api/v1/ingest/measurements", json={"records": rows, "live_demo_tick": live},
                        headers={"X-YONT-IO-Proxy-Token": token, "X-YONT-IO-Client-CN": key + "." + SOURCE})
    reply.raise_for_status()
    receipts = reply.json()["receipts"]
    if len(receipts) != len(rows) or any(r["result"] not in {"accepted", "duplicate"} for r in receipts):
        results = sorted({r["result"] for r in receipts})
        raise RuntimeError(f"Unexpected historian receipt: {len(receipts)}/{len(rows)} {results}")


def stored_until(db, site):
    """Each channel's latest sample (epoch seconds); a replayed tick sends a channel only after it.

    The replay starts at the least advanced channel. When a plant model replaces a site's generic feed, its
    new channels have no history, and the older channels already hold the replayed ticks with the generic
    values: the historian answers a different value under the same record as a conflict.
    """
    channels = [(unit["id"], name) for unit in site["units"] for name in replayed_signals(unit, site)]
    rows = db.execute("""
        SELECT c.equipment, c.signal, latest.source_time FROM unnest(%s::text[], %s::text[]) AS c(equipment, signal)
        JOIN LATERAL (
            SELECT m.source_time FROM measurements m
            WHERE m.site_id=%s AND m.source=%s AND m.equipment_id=c.equipment AND m.signal=c.signal
            ORDER BY m.source_time DESC LIMIT 1
        ) latest ON true
        """, ([equipment for equipment, _ in channels], [name for _, name in channels], site["id"], SOURCE)
    ).fetchall()
    return {(equipment, signal): int(at.timestamp()) for equipment, signal, at in rows}


def database(base, name):
    options = conninfo_to_dict(base)
    if options.get("host") not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("The fleet demo requires loopback PostgreSQL.")
    with psycopg.connect(base, autocommit=True) as db:
        if not db.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone():
            db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    return make_conninfo(base, dbname=name)


DEFAULT_API_WAIT_SECONDS = 180.0


def api_wait_seconds(env=None):
    raw = (os.environ if env is None else env).get("YONT_IO_API_WAIT_SECONDS", "")
    try:
        seconds = float(raw)
    except ValueError:
        return DEFAULT_API_WAIT_SECONDS
    return seconds if seconds > 0 else DEFAULT_API_WAIT_SECONDS


def wait_api(client, url, process, timeout=None):
    deadline = time.monotonic() + (api_wait_seconds() if timeout is None else timeout)
    while True:
        if process.poll() is not None:
            raise RuntimeError(f"Local API stopped during startup ({url}). See .local/fleet-demo.")
        try:
            if client.get(url + "/health/ready").is_success:
                return
        except httpx.HTTPError:
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Local API readiness timed out ({url}).")
        time.sleep(.2)


def feedback_model_service(env, spawn):
    if env.get("YONT_IO_LLAMA_CODE_URL") or env.get("YONT_IO_LLAMA_FEEDBACK_URL"):
        return None
    runner = shutil.which("llama-server")
    entry = demo_code_model()
    root = Path(env.get("YONT_IO_MODEL_ROOT") or ROOT / ".local/models")
    if not runner or not (root / entry["filename"]).is_file():
        return None
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    try:
        command = server_args(entry, root, port, runner, context_size=16384)
        service = spawn("feedback-model", [*command, "--offline"], env)
    except (ValueError, OSError) as exc:
        print(f"Local feedback inference unavailable: {exc}", flush=True)
        return None
    env["YONT_IO_LLAMA_FEEDBACK_URL"] = f"http://127.0.0.1:{port}"
    return service


def run(port, base_port, built_web=False, public=False):
    if built_web and not (ROOT / "web/dist/index.html").is_file():
        raise RuntimeError("Build the portal with npm --prefix web run build first.")
    WORK.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = (WORK / "runner.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    for n in [port, *range(base_port, base_port + len(FLEET) + 1)]:
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", n))
    progress_file = WORK / "last-complete-tick"
    if public:
        progress_file.unlink(missing_ok=True)
    processes = []
    def spawn(name, command, env):
        # In containers the runtime collects child output and rotates it with the portal log.
        if public:
            child = subprocess.Popen(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL)
            processes.append(child)
            return child
        with (WORK / (name + ".log")).open("ab") as log:
            child = subprocess.Popen(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        processes.append(child)
        return child

    def shutdown(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, shutdown)
    primary, journal = (os.environ["YONT_IO_" + name + "_URL"] for name in ("DATABASE", "JOURNAL"))
    # Keep the hosted login database, cookie name and installation identity through the cutover.
    identity = primary if public else database(primary, "yont_io_fleet_identity")
    origin = os.environ["YONT_IO_PUBLIC_ORIGIN"] if public else f"http://127.0.0.1:{port}"
    peers = {s["id"]: f"http://127.0.0.1:{base_port+i}" for i,s in enumerate(FLEET, 1)}
    hydro_observe = public and os.getenv("YONT_IO_HYDRO_OBSERVE") == "1"
    cfb_observe = public and os.getenv("YONT_IO_CFB_OBSERVE") == "1"
    session_id = os.environ["YONT_IO_INSTANCE_ID"] if public else "fleet-demo"
    session_site = os.environ["YONT_IO_SITE_ID"] if public else "fleet"
    enterprise = os.environ["YONT_IO_ENTERPRISE"] if public else "yont.io Demo"
    common = {**os.environ, "YONT_IO_MODE": "pilot", "YONT_IO_FLEET_DEMO": "1", "YONT_IO_SEED": "0",
              "YONT_IO_PUBLIC_ORIGIN": origin, "YONT_IO_ARTIFACT_ORIGIN": "", "YONT_IO_USAGE_REDIS_URL": "",
              "YONT_IO_PLATFORM_IDENTITY_URL": "", "YONT_IO_PLATFORM_SITES": "{}", "YONT_IO_PLATFORM_PEERS": "{}"}
    if not public and "YONT_IO_SMTP_HOST" not in common:
        common.update(YONT_IO_SMTP_HOST="127.0.0.1", YONT_IO_SMTP_PORT="59127", YONT_IO_SMTP_TLS="0")
    uvicorn = [sys.executable, "-m", "uvicorn", "--app-dir", "server", "yont_io.main:app", "--host", "127.0.0.1", "--no-access-log", "--port"]
    tokens, cursors, sites, stored = {}, {}, {}, {}
    voice_socket = None
    if public and common.get("YONT_IO_EMA_MAC_VERIFIER") and not common.get("YONT_IO_EMA_SOCKET"):
        voice_socket = WORK / "report-voice.sock"
    # Startup, termination and retries only affect children created by this runner.
    try:
        with httpx.Client(timeout=12, trust_env=False) as client:
            feedback_model = None if public else feedback_model_service(common, spawn)
            voice_link = None
            if voice_socket:
                common["YONT_IO_EMA_SOCKET"] = str(voice_socket)
                voice_link = spawn("report-voice", [sys.executable, "-m", "uvicorn", "--app-dir", "server",
                                   "yont_io.ema_link:app", "--uds", str(voice_socket), "--no-access-log"],
                                   {"PATH": os.environ["PATH"], "YONT_IO_EMA_MAC_VERIFIER": common["YONT_IO_EMA_MAC_VERIFIER"]})
            central = spawn("identity", [*uvicorn, str(base_port)], {**common, "YONT_IO_DATABASE_URL": identity,
                "YONT_IO_INSTANCE_ID": session_id, "YONT_IO_SITE_ID": session_site, "YONT_IO_ENTERPRISE": enterprise,
                "YONT_IO_JOURNAL_URL": "" if public else journal,
                "YONT_IO_FLEET_PROGRESS_FILE": str(progress_file) if public else "",
                "YONT_IO_LEGACY_SITE_TARGET": hosted.LEGACY_SITE_TARGET if public else "",
                "YONT_IO_PLATFORM_SITES": json.dumps({s["id"]:s["name"] for s in FLEET}), "YONT_IO_PLATFORM_PEERS": json.dumps(peers)})
            wait_api(client, f"http://127.0.0.1:{base_port}", central)
            reader = identity
            facility_env = common.copy()
            if public:
                reader = hosted.identity_reader(primary, session_site, list(peers), common["YONT_IO_PROXY_TOKEN"])
                for secret in ("PILOT_PASSWORD", "ENGINEER_PASSWORD", "AUTH_METHODS", "GOOGLE_CLIENT_SECRET",
                               "GOOGLE_MAIL_CREDENTIALS_B64", "ADMIN_EMAIL_DOMAINS"):
                    facility_env.pop("YONT_IO_" + secret, None)
            for index, site in enumerate(FLEET, 1):
                key = site["id"]
                name = "yont_io_fleet_" + key.replace("demo-", "")
                if public:
                    data = hosted.site_database(primary, name, common["YONT_IO_PROXY_TOKEN"], historian=True)
                    journal_db = hosted.site_database(journal, name, common["YONT_IO_PROXY_TOKEN"])
                else:
                    data, journal_db = database(primary, name), database(journal, name)
                path = WORK / (key + ".json")
                path.write_text(json.dumps(package(site), ensure_ascii=False))
                tokens[key] = secrets.token_urlsafe(32)
                site_env = facility_env.copy()
                site_env["YONT_IO_HYDRO_DASHBOARD_AVAILABLE"] = "1" if hydro_observe and key == "demo-hes" else "0"
                site_env["YONT_IO_CFB_MONITOR_ENABLED"] = "1" if site.get("cfb_simulator") else "0"
                site_env["YONT_IO_CFB_DASHBOARD_AVAILABLE"] = "1" if site.get("cfb_simulator") and cfb_observe else "0"
                if public:
                    for var in ("YONT_IO_WAVE_ROOT", "YONT_IO_WAVE_COPY_ROOT"):
                        directory = Path(common[var]) / key
                        directory.mkdir(mode=0o700, exist_ok=True)
                        site_env[var] = str(directory)
                sites[key] = (spawn(key,[*uvicorn,str(base_port+index)],{**site_env, "YONT_IO_DATABASE_URL":data,
                    "YONT_IO_JOURNAL_URL": journal_db, "YONT_IO_PROXY_TOKEN":tokens[key], "YONT_IO_PACKAGE_FILE":str(path),
                    "YONT_IO_SITE_ID":key,"YONT_IO_INSTANCE_ID":key,"YONT_IO_ENTERPRISE":site["name"],
                    "YONT_IO_PLATFORM_INSTANCE":session_id,"YONT_IO_PLATFORM_IDENTITY_URL":reader}),data)
            for key,(child,data) in sites.items():
                wait_api(client,peers[key],child)
                if common.get("YONT_IO_SMTP_HOST"):
                    spawn(key + "-events-mail", [sys.executable, "-m", "yont_io.notifications"], {
                        **facility_env, "PYTHONPATH": str(ROOT / "server"), "YONT_IO_DATABASE_URL": data,
                        "YONT_IO_SITE_ID": key, "YONT_IO_PLATFORM_IDENTITY_URL": reader,
                    })
                with psycopg.connect(data) as db:
                    site = next(s for s in FLEET if s["id"] == key)
                    grant_source_units(db, site)
                    last = last_complete_tick(db, site)
                    stored[key] = stored_until(db, site)
                    install_hydro_tags(db, site, SOURCE)
                    install_demo_events(db, site, SOURCE, CYCLE)
                cursors[key] = int(last[0].timestamp()) if last and last[0] else 0
            if public:
                config = WORK / "Caddyfile"
                config.write_text(hosted.gateway_config(
                    port, f"http://127.0.0.1:{base_port}", peers,
                    hydro_monitor=peers["demo-hes"] if hydro_observe else None,
                    cfb_monitor=peers["demo-termik"] if cfb_observe else None,
                    voice_socket=voice_socket,
                ))
                gateway_env = {k: v for k, v in os.environ.items() if not k.startswith("YONT_IO_")}
                gateway_env.update(XDG_DATA_HOME=str(WORK), XDG_CONFIG_HOME=str(WORK))
                if hydro_observe or cfb_observe:
                    gateway_env["YONT_IO_HYDRO_METRICS_BIND"] = common["YONT_IO_HYDRO_METRICS_BIND"]
                if hydro_observe:
                    gateway_env["YONT_IO_HYDRO_METRICS_TOKEN"] = tokens["demo-hes"]
                if cfb_observe:
                    gateway_env["YONT_IO_CFB_METRICS_TOKEN"] = tokens["demo-termik"]
                spawn("gateway", ["caddy", "run", "--config", str(config), "--adapter", "caddyfile"], gateway_env)
            else:
                web_env = {**os.environ, "YONT_IO_API_URL": f"http://127.0.0.1:{base_port}", "YONT_IO_DEMO_PEERS": json.dumps(peers)}
                vite = [str(ROOT / "web/node_modules/.bin/vite")]
                if built_web:
                    vite.append("preview")
                spawn("web", [*vite, str(ROOT / "web"), "--host", "127.0.0.1", "--port", str(port), "--strictPort"], web_env)
            print("Live synthetic fleet:", origin + "/map", flush=True)
            # The storage plant's case limits and daily history are set up beside the live run, never before the
            # gateway opens: the portal must answer while they install, and stay up if they fail.
            for key, (_, data) in sites.items():
                site = next(s for s in FLEET if s["id"] == key)
                if site["technology"] == "storage":
                    threading.Thread(target=storage_setup, args=(site, data, peers[key], tokens[key], key),
                                     name=key + "-storage-setup", daemon=True).start()
            while all(p.poll() is None for p in processes if p not in (feedback_model, voice_link)):
                now = int(time.time()) // PERIOD * PERIOD
                for site in FLEET:
                    key = site["id"]
                    # One synthetic day at most: the storage plant's longer case history is sent by storage_setup.
                    start = max(cursors[key]+PERIOD, now-CYCLE)
                    try:
                        # Keep each historical batch within the ingest API's 1,000-record limit.
                        per_tick = sum(len(unit_signals(unit, site)) for unit in site["units"])
                        ticks_per_batch = min(240, 1000 // per_tick)
                        batches = [(first, min(first + (ticks_per_batch - 1) * PERIOD, now - PERIOD))
                                   for first in range(start, now, PERIOD * ticks_per_batch)]
                        if start <= now:
                            batches.append((now, now))
                        for first, last in batches:
                            rows = [r for tick in range(first,last+1,PERIOD) for r in readings(site,tick)
                                    if tick > stored[key].get((r["equipment_id"], r["signal"]), 0)]
                            if rows:
                                send(client, peers[key], tokens[key], key, rows, live=first == last == now)
                            cursors[key] = last
                    except (httpx.HTTPError, RuntimeError) as exc:
                        detail = (f"{exc.response.status_code} {exc.response.text[:200]}"
                                  if isinstance(exc, httpx.HTTPStatusError) else str(exc)[:200])
                        print(f"{key} retrying after {type(exc).__name__}: {detail}", flush=True)
                if public:
                    pending = progress_file.with_suffix(".next")
                    pending.write_text(str(min(cursors.values())))
                    pending.replace(progress_file)
                time.sleep(max(.15, PERIOD - time.time() % PERIOD))
            raise RuntimeError("A demo service stopped; inspect its local log.")
    finally:
        for child in reversed(processes):
            if child.poll() is None: child.terminate()
        for child in processes:
            try: child.wait(timeout=5)
            except subprocess.TimeoutExpired: child.kill(); child.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5173)
    parser.add_argument("--api-port", type=int, default=18140)
    parser.add_argument("--built-web", action="store_true", help="Serve the compiled portal on the private demo listener.")
    parser.add_argument("--hosted", action="store_true", help="Run the Dokploy fleet behind the production HTTP gateway.")
    args = parser.parse_args()
    try: run(args.port, args.api_port, args.built_web, args.hosted)
    except KeyboardInterrupt: pass
    except BlockingIOError: sys.exit("The local fleet demo is already running.")
