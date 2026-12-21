# yont.io

**Shape your own AI**

**Your Own Neural Toolkit for Industrial Operations**

[ Türkçe ](README.tr.md) · [Get started](#get-started) · [Digital twins](#digital-twins) · [Apache 2.0](LICENSE) · [Credits](NOTICE)

Build and run industrial AI on your own hardware. Explore a plant in 3D, follow a temperature alarm back to the sensor that triggered it, and compare your assessment with a recorded SantralPilot AI recommendation. Start with the included synthetic data, then configure your own equipment and measurements.

`Open Source`  `Apache 2.0`  `Self-Hosted`  `Industrial AI`

![The yont.io portal with a cutaway of a hydropower plant](docs/images/yont-io.png)

## Get started

Install Git, Python 3 and Docker with Compose v2. The first build downloads dependencies and compiles the portal, database extensions and Rust analysis worker. Run these commands in a Unix shell.

```sh
git clone https://github.com/watt2work/yont-io.git
cd yont-io
./scripts/fleet-stack up -d --build --wait --wait-timeout 330
```

Open [yont.io locally](http://127.0.0.1:8080/?lang=en). Choose **Get Started** to review the [C01 hydropower case](http://127.0.0.1:8080/santralpilot/c01?lang=en) or open the [battery twin](http://127.0.0.1:8080/twins/battery?lang=en). Both examples work without an account, a GPU or downloaded language model weights.

For the full synthetic fleet, sign in as `operator` or `engineer`. The launcher generates a password for each installation in the local, ignored file `.local/fleet.env`. Read only the corresponding `OPERATOR_PASSWORD` or `ENGINEER_PASSWORD` value locally. Keep this file private and retain it with the database volumes.

```sh
./scripts/fleet-stack ps
bash scripts/yont-io-smoke.sh http://127.0.0.1:8080
./scripts/fleet-stack down
```

The smoke check waits for fresh samples and model monitoring. Run it while the stack is up. The last command stops the installation and keeps the data volumes. To start it again, run `./scripts/fleet-stack up -d`.

## Digital twins

The [fleet catalog](ops/demo/fleet.json) describes six simulated facilities and 28 assets. Open **Map → Atlas → Plants** to move from the fleet to equipment. Follow a reading into **Trend** and use **Events** to review alarms.

| Facility | Equipment in the demonstration |
| --- | --- |
| Yeşilırmak HES | One 60 MW hydroelectric unit and reservoir |
| Ege RES | Twelve 2 MW wind turbines |
| Konya GES | 40 MW solar, a 10 MW / 20 MWh battery and three transformers |
| Trakya Termik | 100 MW thermal unit with a separate synthetic circulating fluidized bed case set |
| İç Anadolu BESS | Four 2.5 MW / 5 MWh storage blocks and four transformers |
| Gediz JES | One 12.3 MW binary geothermal unit |

The six facilities simulate operating conditions. Calibration sources and assumptions are documented in [the plant models](plants/README.md). The recorded demonstrations, training fixtures and replay results do not establish performance at any particular plant.

## What runs locally

- [Vue and TypeScript portal](web/) with English and Turkish interfaces, MapLibre and Three.js scenes.
- [FastAPI services](server/yont_io/) with a shared session, site-specific APIs, access controls and audit records.
- [Local fleet](compose.fleet.yaml) with a Caddy gateway, PostgreSQL historian, separate journal, Rust condition analysis, Prometheus and Grafana. Only the gateway is bound to the host, on loopback.
- [SantralPilot AI](scripts/santralpilot/) with a public C01 walkthrough, evidence checks and optional worker interfaces. Live inference and training require separately provisioned workers and model packages. Model recommendations are advisory. They cannot authorize plant commands.

See the [installation and development guide](docs/installation.md) to adapt the portal, run the tests or connect optional services. The starter stack is intended for local evaluation. Review your authentication, isolation, backups and data permissions before connecting any industrial data.

## License

Watt2Work publishes the original code and documentation under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE), [third-party notices](web/public/licenses/) and the [model catalog](models/catalog.json) for separate credits and terms. Model weights, site credentials and customer records are outside this repository.

*An open-source project by Watt2Work.*
