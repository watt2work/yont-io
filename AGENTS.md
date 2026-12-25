# yont-io

This is the public, self-hosted yont.io application. A new installation starts empty. Keep the hosted demo’s synthetic fleet, twin scenes, trial records, credentials and SantralPilot AI experiments in the private project.

For a shared change, follow [the release procedure](CONTRIBUTING.md#shared-core-releases). Maintainers prepare the same core version and sources in both repositories and open one pull request in each, starting with the public `kalite/yont-core-<version>` branch. Contributors with only this checkout can run all local checks independently.

Start with a failing test. Run `python3 scripts/core-sync check`, `./scripts/check -q`, `npm --prefix web run topology:check`, `npm --prefix web run build` and `python3 scripts/check-site-bundle`. Review the bilingual topology before refreshing its tracked inputs. Check the outgoing site tree with `python3 scripts/verify-site-push --tree HEAD`.
