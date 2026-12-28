# Contributing to yont.io

Start from a clean branch and keep changes focused. Describe how to reproduce a problem with synthetic measurements. Add a regression test and run the relevant [verification steps](docs/installation.md#verification) before opening a pull request.

For a new twin, describe the equipment, units, operating modes, assumptions, calibration sources and expected behavior under missing or stale data. Include both Turkish and English interface text. Credit third-party assets and include their licenses.

Keep customer data, credentials, private hostnames, model weights and operational logs out of issues and pull requests. A simulated result is evidence about the simulator. Record any separate field evaluation and its limitations explicitly.

## Shared core releases

You can build, test and contribute to `yont-io` with a single public checkout. Maintainers apply each shared change to both editions in the same release, with one pull request per repository. Keep the demo fleet, trial inputs, twin scenes and SantralPilot AI experiments in the private project.

The [release manifest](core-release.json) records the project version and a digest of tracked shared sources. [The source policy](scripts/core_release.py) lists eligible paths and exclusions. Run it with Python 3.12 from the checkout root. Source paths, content and the release version must agree. The site and demo deliberately keep different edition flags, deployment files, credentials, trial catalogs and storage.

### Public contributions

Keep `main` as the only long-lived branch. Use a temporary branch or a fork and open a pull request against `main`. The [code owners](.github/CODEOWNERS) cover every path. One of the two owners must approve the current changes. Authors cannot supply their own approval. The `verify` check must pass and all review conversations must be resolved. The repository deletes merged head branches that it owns.

For a standalone contribution that changes shared sources, increase the numeric core version in `pyproject.toml` and `server/yont_io/__init__.py`, then run `uv lock`. Keep the portal package and lockfile versions aligned. Stage any newly reviewed source files explicitly. Run `python3 scripts/core-sync prepare` to calculate the public manifest and `python3 scripts/core-sync check` to verify it. Review any affected topology inputs and follow the [verification steps](docs/installation.md#verification). CI checks the version against the pull request's base commit. Documentation-only changes need no release bump.

After a public release is merged, maintainers verify the approved core and review the matching change in the other edition. Public contributors need only this repository.

### Local pairing

With two trusted checkouts on the same core release, run `python3 scripts/core-sync pair ../peer` once from this checkout. Replace `../peer` with the path to the demo checkout. The command verifies both manifests and saves the paths in each worktree’s Git metadata. Each subsequent `python3 scripts/core-sync check` from either side also checks the other tree. An untracked shared module, a missing peer or a release mismatch fails the check. Unpaired clones still work independently.

Pairing never transfers files. Always name the destination explicitly for `promote` and `record`. To disconnect or relocate a pair, remove only the file shown by `git rev-parse --git-path yont-core-peer` in each worktree. Pair the new paths after checking the baseline.

### Releasing a core change

1. Check the baseline with `python3 scripts/core-sync check ../peer` in two clean checkouts. Use a new core version for shared changes. Update the Python package, lockfile, core constant and relevant compatibility tests. Use the same portal version in both builds.
2. From the checkout with reviewed changes, use the other checkout as the destination. Run `python3 scripts/core-sync promote ../peer` to list affected paths. Review each diff for provenance, dependencies, licensing and private or simulated records. Only code suitable for public release belongs in the shared paths.
3. Run `python3 scripts/core-sync promote ../peer --write --reviewed DIGEST` with the review digest printed by the dry run to apply those changes locally. Any subsequent core edit invalidates that digest. The peer must match its previous manifest. New or removed paths require individual review and explicit staging in both trees. After manual reconciliation, use `python3 scripts/core-sync record ../peer`. The two trees must agree before the manifests can be written.
4. Run `python3 scripts/core-sync check ../peer` and the [verification steps](docs/installation.md#verification) in both checkouts. Review the site image with fresh volumes and test the demo on separate volumes. Commit only reviewed paths, including the release manifests.
5. Open the public release branch `kalite/yont-core-<version>` first. The demo pull request checks the public manifest on main or this branch. Demo main requires a matching public main. Land the public release first. Only maintainers who explicitly pair checkouts or name a peer check both local trees. Site installation and operation require no demo access.

## Before pushing

Run `python3 scripts/verify-site-push --install` once in each trusted checkout and again after reviewing a policy update. This installs a local copy in the Git hooks directory and preserves unrelated hooks. Integrate it manually if you already use a pre-push hook. The site hook scans each outgoing commit, including files subsequently deleted. The demo hook blocks pushes to the public upstream. Run `python3 scripts/verify-site-push --tree HEAD` to check a site commit directly.

The site check covers tracked paths outside the shared core too. Hosted records, replay sources, data exports, unknown binary files and known inline demo signatures fail the guard. Changes to approved research tables, map files and binary assets require independent provenance review and updated checksums. Review all diffs and commit messages for sensitive content before publishing. Local hooks are optional for other clones and can be bypassed. CI checks the submitted tree after it has reached GitHub.
