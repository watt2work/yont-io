# Running yont.io

The [quick start](../README.md#get-started) installs an isolated demonstration. Use the local fleet to explore a site, then decide which data sources and operating rules apply to your own installation. No registration with a hosted platform is required.

## How the fleet works

The [launcher](../scripts/fleet-stack) creates `.local/fleet.env` with a private session key, proxy token, database credentials and pilot passwords. The initialisation container creates a signing key pair once. The main PostgreSQL service stores historical measurements and the journal has its own database and credentials. Both stay on internal networks. The portal exposes a single listener on the loopback interface.

A shared API manages the session and permissions. Caddy forwards each `/sites/{site}/api/v1/` request to the corresponding facility API. The [simulator](../ops/demo/serve.py) submits measurements on a 15-second cycle by default. The [site definitions](../ops/demo/fleet.json) drive the catalog. A site can have transformers and storage as well as a generator. Do not treat transformer capacity as additional generation.

| Check | Expected result after warm-up |
| --- | --- |
| `/health/ready` | The portal can serve requests |
| `/health/fleet` | Recent ingestion receipts across all six sites |
| `/health/hydro-monitor` and `/health/cfb-monitor` | HTTP 404. Both monitor stacks have been withdrawn. |
| `/case-images/`, `/santralpilot/c01`, `/hydro-observe/`, `/cfb-observe/` | HTTP 410. Do not republish old static assets. |
| `/sites/demo-ges/api/v1/session` | HTTP 401 without an authorized session |

For a fresh installation allow time for the sample histories to populate. Inspect service status with `./scripts/fleet-stack ps -a` and recent startup messages with `./scripts/fleet-stack logs --tail 50 portal`. Review logs for private data before sharing. The one-shot init service should have exited with status zero.

If Docker has exhausted its automatic address pools, choose three unused subnets on your machine and create a local `.local/compose.override.yaml`. The launcher loads it automatically. Adapt these example ranges to avoid your host, Docker and VPN routes.

```yaml
networks:
  ingress:
    ipam:
      config: [{subnet: 10.245.90.0/27}]
  data:
    ipam:
      config: [{subnet: 10.245.90.32/27}]
  audit:
    ipam:
      config: [{subnet: 10.245.90.64/27}]
```

## Development

Use Python 3.12, uv, Node.js 22, npm, Rust with Cargo, and Docker Compose. Run commands from the checkout root.

```sh
uv sync --locked --python 3.12
npm --prefix web ci
./scripts/fleet-demo
```

The development portal uses `http://127.0.0.1:5173`. Development databases use loopback ports 56471 and 56472. Their separate credentials are in `.local/pilot.env`. To run the single-site pilot, build the web application and run `./scripts/pilot-db` followed by `./scripts/serve`. That portal listens on loopback port 8000.

### Verification

```sh
npm --prefix web run topology:check
npm --prefix web run build
./scripts/check -q
uv run --locked --with paho-mqtt==2.1.0 pytest -q ops/tests
cargo test --locked --manifest-path analytics/Cargo.toml
cargo test --locked --manifest-path edge/Cargo.toml
(cd web && npx playwright install chromium)
./scripts/e2e
```

The database suite provisions and removes its own test containers. Optional tests require additional model services, a release-signing fixture or recorded weather data. Browser tests for writes, external workers and multi-site access use separate opt-in flags. Run them only on isolated synthetic installations. Review the topology catalog after changing a deployment input. Run `npm --prefix web run topology:review` to update its recorded fingerprints once the diagram matches the change.

## A site of your own

1. Start with approved, read-only measurements. Map the equipment, signal names, source time, units and quality flags. Preserve provenance when normalizing units. See the [plant models](../plants/README.md) and [solar transformer tests](../tests/core/test_ges_transformers.py).
2. Give each installation distinct database volumes, signing keys and session credentials. Review the site grants and enable your chosen identity method. The local pilot logs in with generated passwords. An externally reachable deployment requires an HTTPS origin and a trusted proxy. See the [Dokploy guide](../deploy/dokploy/README.md).
3. Review the thresholds, sampling cadence and model behavior with site engineers. Keep the synthetic fleet separate from operational records. Do not connect the demonstration to control outputs.

## SantralPilot AI

The portal continues to support fixed well, route and basin studies. The [worker](../scripts/santralpilot/hosted_worker.py) polls the portal only for these requests. Use HTTPS for `YONT_IO_PUBLIC_ORIGIN` and set `YONT_IO_WORKER_HOME` to the private directory containing the enrolled worker key. An optional `YONT_IO_SP_ADAPTER_SHA256` must agree with the portal.

Email delivery, Google login and external model workers require explicit configuration. Demo requests need a mail transport and `YONT_IO_DEMO_RECIPIENT`. Keep provider credentials and any site data outside the checkout and the container image.

## Artifacts

The [synthetic cases](../web/src/artifacts/scenarios/catalog.ts) use fictional pairs of readings. Each code combines a technology and a topic. Codes stay the same across languages, filters and shuffles. No case maps to an earlier record. The four [hydropower calculations](../web/src/artifacts/hydro-exercises.ts) include public method references and invented input ranges. Both features run in the browser without querying instruments, storing results or training a model.

The previous catalog, dashboard services, trial replay and model dispatch paths remain withdrawn for source review. Install a clean web build. Check for previously deployed dashboard containers, stale assets and external caches separately. Maintain the existing volumes, access logs and database records. This change does not alter existing installations by itself.
