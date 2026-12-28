"""Release checks work with two tiny local checkouts and no network."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/core-sync"


class CoreSyncTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.site, self.demo = root / "site", root / "demo"
        for checkout in (self.site, self.demo):
            (checkout / "web/src").mkdir(parents=True)
            (checkout / "scripts").mkdir()
            shutil.copyfile(SCRIPT, checkout / "scripts/core-sync")
            (checkout / "server/yont_io").mkdir(parents=True)
            self.set_version(checkout, "1.0.0")
            (checkout / "web/package.json").write_text('{"version":"1.0.0"}')
            (checkout / "web/package-lock.json").write_text(
                '{"version":"1.0.0","packages":{"":{"version":"1.0.0"}}}'
            )
            (checkout / "web/edition.json").write_text(json.dumps({"demo": checkout == self.demo}))
            (checkout / "web/src/app.ts").write_text("original")
            subprocess.run(["git", "init", "-q"], cwd=checkout, check=True)
            subprocess.run(["git", "add", "--", "pyproject.toml", "scripts/core-sync", "web/edition.json",
                            "web/src/app.ts", "server/yont_io/__init__.py", "uv.lock", "web/package.json",
                            "web/package-lock.json"], cwd=checkout, check=True)
        for name in ("core_release.py", "site_policy.py", "edition-paths.txt", "site-assets.sha256", "verify-site-push"):
            guard = SCRIPT.with_name(name)
            for root in (self.demo, self.site):
                shutil.copyfile(guard, root / "scripts" / name)
                subprocess.run(["git", "add", "--", f"scripts/{name}"], cwd=root, check=True)
        self.sync("record", self.site)

    def sync(self, *args, ok=True, cwd=None):
        env = {**os.environ, "GITHUB_ACTIONS": "false"}
        result = subprocess.run([sys.executable, "scripts/core-sync", *args], cwd=cwd or self.demo,
                                capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def set_version(self, root, version):
        (root / "pyproject.toml").write_text(f'[project]\nversion = "{version}"\n')
        (root / "uv.lock").write_text(f'[[package]]\nname = "yont-io"\nversion = "{version}"\n')
        (root / "server/yont_io/__init__.py").write_text(f'CORE_VERSION = "{version}"\n')

    def test_unchanged_release_and_dry_run_are_read_only(self):
        before = (self.demo / "core-release.json").read_bytes()
        self.sync("check", self.demo, cwd=self.site)
        self.assertIn("Dry run: 0 paths", self.sync("promote", self.demo, cwd=self.site))
        self.assertEqual((self.site / "core-release.json").read_bytes(), before)
        self.assertEqual((self.demo / "core-release.json").read_bytes(), before)

    def test_site_can_prepare_a_forward_release_without_demo_access(self):
        previous = (self.demo / "core-release.json").read_bytes()
        self.demo.rename(self.demo.with_name("offline"))
        self.set_version(self.site, "1.0.10")
        (self.site / "web/src/app.ts").write_text("new code")
        self.sync("prepare", cwd=self.site)
        self.sync("prepare", cwd=self.site)
        self.assertIn("1.0.10", self.sync("check", cwd=self.site))
        self.assertEqual((self.demo.with_name("offline") / "core-release.json").read_bytes(), previous)

    def test_prepare_rejects_reuse_downgrade_and_wrong_edition(self):
        self.assertIn("public site", self.sync("prepare", ok=False))
        manifest = self.site / "core-release.json"
        previous = manifest.read_bytes()
        (self.site / "web/src/app.ts").write_text("different code")
        for version in ("1.0.0", "0.9.99"):
            self.set_version(self.site, version)
            self.assertIn("newer", self.sync("prepare", cwd=self.site, ok=False))
            self.assertEqual(manifest.read_bytes(), previous)

    def test_release_rejects_inconsistent_package_metadata_before_record(self):
        for name in ("uv.lock", "server/yont_io/__init__.py", "web/package-lock.json"):
            with self.subTest(name=name):
                for root in (self.site, self.demo):
                    path = root / name
                    original = path.read_text()
                    path.write_text(original.replace("1.0.0", "1.0.1"))
                self.assertIn("version", self.sync("record", self.site, ok=False))
                for root in (self.site, self.demo):
                    (root / name).write_text(original)

    def test_record_cannot_reuse_a_published_version(self):
        for root in (self.demo, self.site):
            (root / "web/src/app.ts").write_text("new code without a bump")
        before = (self.demo / "core-release.json").read_bytes()
        self.assertIn("newer", self.sync("record", self.site, ok=False))
        for root in (self.demo, self.site):
            self.assertEqual((root / "core-release.json").read_bytes(), before)

    def test_prepare_can_revise_the_same_unmerged_release(self):
        def git(*args):
            subprocess.run(["git", "-c", "user.email=checks@example.invalid", "-c", "user.name=Checks",
                            *args], cwd=self.site, check=True)
        git("add", "--", "core-release.json")
        git("commit", "-qm", "Published baseline")
        git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.set_version(self.site, "1.0.1")
        self.sync("prepare", cwd=self.site)
        (self.site / "web/src/app.ts").write_text("revision after review")
        self.sync("prepare", cwd=self.site)
        self.assertIn("1.0.1", self.sync("check", cwd=self.site))

    def test_independent_check_includes_untracked_core_paths(self):
        (self.site / "web/src/new.ts").write_text("untracked")
        self.assertIn("Untracked core file", self.sync("check", cwd=self.site, ok=False))

    def test_paired_check_detects_one_sided_updates_from_either_checkout(self):
        self.sync("pair", self.site)
        self.sync("pair", self.demo, cwd=self.site)
        for source, peer in ((self.site, self.demo), (self.demo, self.site)):
            with self.subTest(source=source.name):
                file = source / "web/src/app.ts"
                file.write_text("changed")
                self.assertIn("web/src/app.ts", self.sync("check", cwd=peer, ok=False))
                self.assertEqual((peer / "web/src/app.ts").read_text(), "original")
                file.write_text("original")
                self.sync("check", cwd=peer)

    def test_pair_is_local_and_does_not_enable_implicit_writes(self):
        self.sync("pair", self.site)
        for root in (self.demo, self.site):
            status = subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True)
            self.assertNotIn("peer", status)
            for action in ("record", "promote"):
                self.assertIn("second local checkout", self.sync(action, cwd=root, ok=False))
        sample = self.demo / "web/src/artifacts/scenarios/example.ts"
        sample.parent.mkdir(parents=True)
        sample.write_text("trial only")
        subprocess.run(["git", "add", "--", str(sample)], cwd=self.demo, check=True)
        self.sync("check", cwd=self.site)
        self.assertFalse((self.site / sample.relative_to(self.demo)).exists())
        self.site.rename(self.site.with_name("moved"))
        self.assertIn("separate Git checkout", self.sync("check", ok=False))

    def test_paired_check_flags_untracked_source_without_copying_it(self):
        self.sync("pair", self.site)
        (self.demo / "web/src/new.ts").write_text("new module")
        self.assertIn("web/src/new.ts", self.sync("check", cwd=self.site, ok=False))
        self.assertIn("web/src/new.ts", self.sync("promote", self.site, ok=False))
        self.assertFalse((self.site / "web/src/new.ts").exists())

    def test_pair_conflict_leaves_both_previous_settings_intact(self):
        other = self.site.with_name("other")
        shutil.copytree(self.site, other)
        self.sync("pair", self.site)
        self.assertIn("already paired", self.sync("pair", self.demo, cwd=other, ok=False))
        (self.demo / "web/src/app.ts").write_text("changed")
        self.sync("check", cwd=other)
        self.assertIn("web/src/app.ts", self.sync("check", cwd=self.site, ok=False))

    def test_failed_pair_keeps_independent_checks(self):
        (self.site / "web/src/app.ts").write_text("changed")
        self.assertIn("web/src/app.ts", self.sync("pair", self.site, ok=False))
        self.sync("check")

    def test_review_then_promote_only_shared_code(self):
        for name in (".env", "ops/demo/fleet.json", "web/src/santralpilot/data.ts", "web/src/input.json"):
            path = self.demo / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text("demo fixture")
            subprocess.run(["git", "add", "-f", "--", name], cwd=self.demo, check=True)
        self.set_version(self.demo, "1.0.1")
        (self.demo / "web/src/app.ts").write_text("updated")
        self.sync("check", ok=False)
        self.sync("record", self.site, ok=False)
        self.assertIn("Dry run: 4 paths", self.sync("promote", self.site))
        self.assertEqual((self.site / "web/src/app.ts").read_text(), "original")
        preview = self.sync("promote", self.site)
        self.sync("promote", self.site, "--write", "--reviewed", preview.split("Review digest: ")[1].split()[0])
        self.assertEqual((self.site / "web/src/app.ts").read_text(), "updated")
        self.sync("check", self.site)
        self.assertFalse(json.loads((self.site / "web/edition.json").read_text())["demo"])
        self.assertFalse(any(p for p in self.site.rglob("*") if p.is_file() and p.read_bytes() == b"demo fixture"))

    def test_refuse_unreviewed_targets_and_paths(self):
        target = self.site / "web/src/app.ts"
        target.write_text("local edit")
        self.sync("promote", self.site, "--write", ok=False)
        self.assertEqual(target.read_text(), "local edit")
        target.write_text("original")
        (self.demo / "web/src/new.ts").write_text("needs review")
        subprocess.run(["git", "add", "--", "web/src/new.ts"], cwd=self.demo, check=True)
        self.assertIn("No files copied", self.sync("promote", self.site, "--write", ok=False))
        self.assertFalse((self.site / "web/src/new.ts").exists())
        target.unlink()
        target.symlink_to(self.demo / "web/src/app.ts")
        self.assertIn("linked core file", self.sync("promote", self.site, "--write", ok=False))

    def test_site_rejects_demo_payload_even_outside_core(self):
        for name in ("ops/demo/fleet.json", "web/src/santralpilot/data.ts", "web/public/cache.dump",
                     "server/yont_io/demo_seed.py", "web/src/artifacts/hydro-exercises.ts",
                     "server/yont_io/hydro_data/kaplan_quality.csv", "web/src/new-fixtures.json", "server/yont_io/backup.sqlite3", ".env.production"):
            with self.subTest(name=name):
                path = self.site / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text("not a facility")
                subprocess.run(["git", "add", "-f", "--", name], cwd=self.site, check=True)
                self.assertIn("Forbidden", self.sync("check", self.site, ok=False))
                subprocess.run(["git", "rm", "-qf", "--", name], cwd=self.site, check=True)

    def test_reject_embedded_fleet_or_training_data_before_writing(self):
        target = self.site / "web/src/app.ts"
        # Construct the forbidden signatures only in the disposable test repositories.
        for example in ('export const name = "demo-' 'hes"', 'export const data = {"rows"' ':[[1,2]],"inputs":{},"labels":[]}',
                        'export const data = "Yeşilırmak ' 'HES"', 'export const data = "Gediz ' 'JES"'):
            (self.demo / "web/src/app.ts").write_text(example)
            self.assertIn("Forbidden", self.sync("promote", self.site, ok=False))
            self.assertEqual(target.read_text(), "original")

    def test_review_applies_only_to_the_exact_diff(self):
        target = self.site / "web/src/app.ts"
        source = self.demo / "web/src/app.ts"
        source.write_text("safe")
        self.assertIn("reviewed", self.sync("promote", self.site, "--write", ok=False))
        token = self.sync("promote", self.site).split("Review digest: ")[1].split()[0]
        source.write_text("later")
        self.sync("promote", self.site, "--write", "--reviewed", token, ok=False)
        self.assertEqual(target.read_text(), "original")

    def test_record_cannot_bless_payload_inside_shared_code(self):
        for root in (self.demo, self.site):
            (root / "web/src/app.ts").write_text('export const rows = [{"id":"demo-' 'ges"}]')
        self.assertIn("Forbidden", self.sync("record", self.site, ok=False))

    def test_site_hook_blocks_intermediate_payload_before_push(self):
        def git(*args, check=True):
            return subprocess.run(["git", "-c", "user.email=checks@example.invalid", "-c", "user.name=Checks",
                                   *args], cwd=self.site, text=True, capture_output=True, check=check)

        remote = self.site.parent / "remote.git"
        git("init", "--bare", "-q", str(remote))
        git("remote", "add", "origin", str(remote))
        git("add", "--", "core-release.json")
        git("commit", "-qm", "Site baseline")
        subprocess.run([sys.executable, "scripts/verify-site-push", "--install"], cwd=self.site,
                       capture_output=True, check=True)
        git("push", "-q", "origin", "HEAD:refs/heads/main")
        before = git("ls-remote", "origin").stdout
        (self.site / "temporary.json").write_text("[]")
        git("add", "--", "temporary.json")
        git("commit", "-qm", "Unexpected export")
        git("rm", "-q", "--", "temporary.json")
        git("commit", "-qm", "Remove export")
        refused = git("push", "origin", "HEAD:refs/heads/main", check=False)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Forbidden site payload", refused.stderr)
        self.assertEqual(before, git("ls-remote", "origin").stdout)

    def test_demo_hook_rejects_direct_public_push(self):
        result = subprocess.run([sys.executable, "scripts/verify-site-push", "--pre-push", "demo", "origin",
                                 "git@github.com:watt2work/yont-io.git"], cwd=self.demo, input="",
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("public upstream", result.stderr)

    def test_renamed_binary_is_not_an_approved_asset(self):
        path = self.site / "web/src/cover.png"
        path.write_bytes(b"unreviewed\x00content")
        subprocess.run(["git", "add", "--", "web/src/cover.png"], cwd=self.site, check=True)
        self.assertIn("Forbidden", self.sync("check", self.site, ok=False))

    def test_renamed_inline_case_material_is_blocked(self):
        for fields in (("case_id", "packet_id", "next_check", "decision"),
                       ("key", "question", "readings", "check"),
                       ("fields", "assumption", "question", "solve"),
                       ("evidence_revision", "atFit", "observations"),
                       ("coordinates", "commissioned", "technology", "units", "attributes"),
                       ("cycleS", "stepS", "signals")):
            # Dummy fields exercise detection without carrying a private example into the tests.
            payload = json.dumps(dict.fromkeys(fields), indent=3, sort_keys=True)
            with self.subTest(fields=fields):
                (self.demo / "web/src/app.ts").write_text(f"export const sample = {payload}")
                self.assertIn("Forbidden", self.sync("promote", self.site, ok=False))
                self.assertEqual((self.site / "web/src/app.ts").read_text(), "original")


class PublicReviewTest(unittest.TestCase):
    def test_two_owners_cover_the_whole_tree_including_this_policy(self):
        owners = SCRIPT.parents[1] / ".github/CODEOWNERS"
        rules = [line.split() for line in owners.read_text().splitlines() if line and not line.startswith("#")]
        self.assertEqual(rules, [["*", "@aserdargun", "@cihantaylan"]])
