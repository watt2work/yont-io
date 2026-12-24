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
            (checkout / "pyproject.toml").write_text('[project]\nversion = "1.0.0"\n')
            (checkout / "web/edition.json").write_text(json.dumps({"demo": checkout == self.demo}))
            (checkout / "web/src/app.ts").write_text("original")
            subprocess.run(["git", "init", "-q"], cwd=checkout, check=True)
            subprocess.run(["git", "add", "--", "pyproject.toml", "scripts/core-sync", "web/edition.json",
                            "web/src/app.ts"], cwd=checkout, check=True)
        self.sync("record", self.site)

    def sync(self, *args, ok=True):
        env = {**os.environ, "GITHUB_ACTIONS": "false"}
        result = subprocess.run([sys.executable, "scripts/core-sync", *args], cwd=self.demo,
                                capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_review_then_promote_only_shared_code(self):
        for name in (".env", "ops/demo/fleet.json", "web/src/santralpilot/data.ts", "web/src/input.json"):
            path = self.demo / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text("demo fixture")
            subprocess.run(["git", "add", "-f", "--", name], cwd=self.demo, check=True)
        (self.demo / "web/src/app.ts").write_text("updated")
        self.sync("check", ok=False)
        self.sync("record", self.site, ok=False)
        self.assertIn("Dry run: 1 paths", self.sync("promote", self.site))
        self.assertEqual((self.site / "web/src/app.ts").read_text(), "original")
        self.sync("promote", self.site, "--write")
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
