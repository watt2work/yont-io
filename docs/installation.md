# Running yont.io by watt2work

The [quick start](../README.md#get-started) creates a self-hosted installation. A fresh database gets schema, access settings and installation metadata. The facility list, equipment, data sources, measurements, alarms and trials start empty. The [hosted demo](https://yont.io/?lang=en) runs separately with synthetic data.

## Site stack

The [launcher](../scripts/site-stack) uses the [site manifest](../compose.yaml) and generates private credentials in `.local/site.env`. The one-shot init container creates a signing key pair once. The main PostgreSQL service stores historical measurements. The journal has its own database and credentials. Both stay on internal networks. The portal listens on loopback. To use a different port, set `YONT_IO_PORT` in the site environment file before startup.

Use a different Compose project, ports, credentials and volumes for each installation. Keep backups of the databases, key volume and private configuration together. A rebuild never clears an existing database. If upgrading a database created with a previous schema, review the [historian migration](historian-upgrade.md) before startup. Leave existing demonstration volumes separate. The old `scripts/fleet-stack` command now uses the site launcher, under the new project name `yont-io-site`. Stop any old project with its original manifest and settings before reusing the port.

| Check | Fresh installation |
| --- | --- |
| `/health/ready` | HTTP 200 with `distribution: site` and the core version |
| `/api/v1/session/providers` | `synthetic: false` |
| `/health/fleet` | HTTP 404 |
| After sign-in | No site or equipment selected. A guide and an optional SantralPilot AI request are available. |

Inspect startup with `./scripts/site-stack ps -a` and `./scripts/site-stack logs --tail 50 portal`. A successful init exits with status zero. Check logs for private data before sharing them.

## Register your equipment

1. Before starting the first time, decide whether to use the default installation and site identifiers (`site` and `local`). You can set `YONT_IO_INSTANCE_ID`, `YONT_IO_SITE_ID` and `YONT_IO_ENTERPRISE` in `.local/site.env`. Installation and site IDs must stay consistent with the database.
2. Prepare an approved UTF-8 JSON file at `.local/site-config/plant.json`. The launcher mounts only that configuration directory read-only at `/run/site`. Grant the container account (UID 10001) directory traversal and file read access for this package. Keep secrets outside that directory.
3. Use a top-level object with two arrays. Each entry in `assets` needs a unique `id`, a `name` and a `kind`. Give the site asset the configured site ID and kind `site`. Equipment may declare a `signals` array of signal names. Each entry in `sources` needs an `id` and an `equipment_ids` array containing only IDs declared in this package. The [installer](../server/yont_io/install.py) lists supported optional attributes.
4. Set `YONT_IO_PACKAGE_FILE=/run/site/plant.json` in `.local/site.env`, run `./scripts/site-stack up -d --wait` and sign in again. Verify the equipment list and access grants. A restart reuses the IDs. Removing the file does not erase registered assets. Unset the variable before removing the file.
5. Connect only approved measurement sources. Check units, source time and quality flags with site engineers. Registering equipment does not create measurements. Enable `YONT_IO_RECEIPT_OUTBOX=1` only with an MQTT relay and `YONT_IO_CONDITION_QUEUE=1` only with an analysis worker.

Review authentication, backups, network isolation and authorization before connecting industrial data. For an externally accessible portal, configure HTTPS and a trusted proxy. See the [Dokploy guide](../deploy/dokploy/README.md).

## Network addresses

If Docker has exhausted its automatic address pools, choose three unused subnets on your machine and create a local `.local/compose.site.override.yaml`. The launcher loads it automatically. Adapt these example ranges to avoid your host, Docker and VPN routes.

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

Use Python 3.12, uv, Node.js 22, npm, Rust with Cargo and Docker Compose. Run commands from the checkout root.

```sh
uv sync --locked --python 3.12
npm --prefix web ci
npm --prefix web run build
./scripts/pilot-db
./scripts/serve
```

This development server uses loopback port 8000. New development databases start empty on ports 56471 and 56472. Their credentials are in `.local/pilot.env`. A previously created environment may have seeding enabled. Keep it separate. For UI development use `npm --prefix web run dev` in another terminal.

### Verification

```sh
uv run --locked python scripts/core-sync check
npm --prefix web run topology:check
npm --prefix web run build
python3 scripts/check-site-bundle
./scripts/check -q
uv run --locked --with paho-mqtt==2.1.0 pytest -q ops/tests
cargo test --locked --manifest-path analytics/Cargo.toml
cargo test --locked --manifest-path edge/Cargo.toml
(cd web && npx playwright install chromium)
./scripts/e2e
```

The browser suite builds synthetic fixtures under its temporary directory and removes them on exit. The developer-only `scripts/fleet-demo` command uses a separate Vite configuration. Neither writes to the site bundle.

The database suite provisions and removes its own test containers. Optional tests require additional model services, a release-signing fixture or recorded weather data. Browser tests for writes, external workers and multi-site access use separate opt-in flags. Run them only on isolated synthetic installations. Review the topology catalog after changing a deployment input. Run `npm --prefix web run topology:review` to update its recorded fingerprints once the diagram matches the change.

## SantralPilot AI

Use the [hosted trial](https://yont.io/santralpilot/basin?lang=en) to explore synthetic scenarios. Use the local portal’s SantralPilot AI action to open an editable email to [Watt2Work](mailto:hello@watt2work.com). Only the sender can send it. The draft contains fixed text, without installation identifiers, measurements or keys. Requesting a conversation never enrolls a worker, authorizes remote access or sends equipment commands.

## Artifacts

A new site has no imported example catalog. Development scenarios and test fixtures remain in the source tree for contributors. The site build excludes the synthetic exercises and demo scene files. Review any assets you add for licensing and protect the artifact origin separately. For shared releases, follow the [core checks](../CONTRIBUTING.md#shared-core-releases).
