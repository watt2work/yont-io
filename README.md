# yont-io

`watt2work/yont-io` is the public repository for the self-hosted yont.io application. Watt2Work maintains the [shared core](CONTRIBUTING.md#shared-core-releases) here and in the hosted demo. SantralPilot AI development, synthetic fleet data and demonstration twins stay in a separate private workspace.

**Shape your own AI** · Your Own Neural Toolkit for Industrial Operations

[Türkçe](README.tr.md) · [Get started](#get-started) · [Try SantralPilot AI](https://yont.io/santralpilot/basin?lang=en) · [Apache 2.0](LICENSE) · [Credits](NOTICE)

Run an industrial workspace on your own hardware. Connect approved data sources, trace equipment readings over time, investigate alarms and review maintenance decisions with your team. The portal supports English and Turkish.

**A fresh installation starts empty.** You choose the equipment and measurements to register. No account with Watt2Work, hosted AI service or model download is required to run the site.

## Get started

Install Git, Python 3 and Docker with Compose v2. The first build downloads dependencies and compiles the portal, database extensions and Rust analysis worker. Run these commands in a Unix shell.

```sh
git clone https://github.com/watt2work/yont-io.git
cd yont-io
./scripts/site-stack up -d --build --wait --wait-timeout 330
```

Open the [local portal](http://127.0.0.1:8080/?lang=en). Sign in as `operator` or `engineer` using the corresponding `OPERATOR_PASSWORD` or `ENGINEER_PASSWORD` from the private file `.local/site.env`. The launcher generates these values once. Keep that file with your backups and out of version control.

The portal will show an empty workspace. [Add a local installation package](docs/installation.md#register-your-equipment) when you are ready. You can run these checks and stop the stack without removing the volumes.

```sh
./scripts/site-stack ps
bash scripts/yont-io-smoke.sh http://127.0.0.1:8080
./scripts/site-stack down
```

Start it again with `./scripts/site-stack up -d`. Before upgrading an existing installation, back it up and read the [historian upgrade guide](docs/historian-upgrade.md).

## Digital twins and SantralPilot AI

In the [hosted demonstration](https://yont.io/?lang=en), explore a [river basin](https://yont.io/santralpilot/basin?lang=en) or a [battery twin](https://yont.io/twins/battery?lang=en) with synthetic data. These examples run separately from your installation. The results illustrate a decision process. Site performance requires separate evaluation.

To discuss running SantralPilot AI on your own installation, choose the SantralPilot AI request on the home page or [contact Watt2Work](mailto:hello@watt2work.com?subject=SantralPilot%20AI). The portal opens a draft in your mail client. You decide whether to send it. The draft includes no plant data or credentials and grants no remote access. Keep any later data sharing and access approvals separate.

## What runs locally

- The [Vue portal](web/) and [FastAPI services](server/yont_io/) provide the workspace, access controls and audit records.
- The [site stack](compose.yaml) separates the PostgreSQL historian and journal. Only the portal listens on host loopback. The simulator, demonstration scenes and SantralPilot trial handlers are excluded from the site image.
- The [shared core release](core-release.json) ties the site and hosted demo to the same reviewed code. Hosted demo records are kept out of the site sources. Tests generate their own temporary inputs. See [contributing](CONTRIBUTING.md) and the [installation guide](docs/installation.md).

## License

Watt2Work publishes the original code and documentation under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE), [third-party notices](web/public/licenses/) and the [model catalog](models/catalog.json) for separate credits and terms.
