# Deploying an empty site with Dokploy

The local [Compose file](../../compose.yaml) is the source of the deployment configuration. Generate a separate manifest from the same revision as the images. Replace the example registry and domain.

```sh
./scripts/render-dokploy ghcr.io/example/plant --hostname twins.example > compose.prod.yml
docker compose -f compose.prod.yml config --no-interpolate --quiet
```

1. Build `ghcr.io/example/plant-portal:main` using the root Dockerfile and `ghcr.io/example/plant-historian:main` using [ops/db](../../ops/db/). The generated `x-build` fields describe the contexts for an external build service. Supply the release commit as the portal build argument `DEPLOY_SHA`. Publish the images to a registry the deployment host can read.
2. Use a dedicated Compose project with fresh volumes and `compose.prod.yml` as its manifest. Configure six independent random values in the deployment environment. Use at least 32 random bytes encoded as hexadecimal per value. Keep them stable across restarts. The required names are `SESSION_KEY`, `PROXY_TOKEN`, `MAIN_PASSWORD`, `JOURNAL_PASSWORD`, `OPERATOR_PASSWORD` and `ENGINEER_PASSWORD`. Do not reuse local credentials.
3. Attach the portal to the existing `dokploy-network` and route the selected host to service `portal` on internal HTTP port 8000. The manifest includes the external network reference. Leave the databases and monitoring services on their internal networks. Keep separate credentials, volume names and hostnames for each installation.
4. Deploy, wait for the one-shot initialisation to finish and check the service health. Ensure the incoming Host and HTTPS scheme reach the application. Verify that the correct service responds to this hostname at the gateway before connecting public DNS. If using a tunnel, add only the new hostname to its ingress.
5. Run the following checks from a client with access to the published hostname.

```sh
EXPECTED_REVISION="$(git rev-parse HEAD)" bash scripts/yont-io-smoke.sh https://twins.example
```

Before importing a site package, verify that sign-in shows no sites or assets and that /health/fleet returns 404. Mount approved packages separately as read-only files and set YONT_IO_PACKAGE_FILE to the container path. Configure external accounts only after testing the identity provider callbacks for the new origin. Withdraw the new route if the target, identity checks or monitoring are wrong. Keep volumes intact during rollback.
