"""Exercise the public commands against a committed template distribution."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


@unittest.skipIf((ROOT / ".studio/managed.json").exists(), "A game checkout is a deployment target.")
class DistributionTest(unittest.TestCase):
    def git(self, cwd, *args):
        subprocess.run(["git", "-c", "user.name=Studio QA", "-c", "user.email=qa@example.invalid",
                        *args], cwd=cwd, check=True, capture_output=True)

    def cli(self, checkout, *args):
        return subprocess.run([sys.executable, "-B", str(checkout / ".studio/scripts/studio.py"), *args],
                              cwd=checkout, check=True, capture_output=True, text=True).stdout

    def test_public_install_and_update_preserve_the_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            host, release = base / "existing game", base / "next release"
            host.mkdir()
            self.git(host, "init", "-q")
            instructions = host / "AGENTS.md"
            instructions.write_text("# Project instructions\n")
            (host / "project.godot").write_text("config_version=5\n")
            self.git(host, "add", ".")
            self.git(host, "commit", "-qm", "Seed the existing project")
            self.cli(ROOT, "install", host)
            self.assertFalse((host / ".studio").exists())
            self.cli(ROOT, "install", host, "--apply")
            self.assertEqual(len(json.loads(self.cli(host, "validate"))["roles"]), 5)
            self.assertIn("Godot", (host / "studio-project/status.md").read_text())
            memory = host / "studio-project/brief.md"
            memory.write_text("Project-owned brief\n")
            local = host / ".studio/local/team.yaml"
            local.parent.mkdir(exist_ok=True)
            local.write_text('{"artist":{"effort":"low"}}')
            self.git(base, "clone", "-q", "--no-hardlinks", str(ROOT), str(release))
            version = (release / "VERSION").read_text().strip().split(".")
            version[-1] = str(int(version[-1]) + 1)
            (release / "VERSION").write_text(".".join(version) + "\n")
            change = Path(".studio/workflows/beta.md")
            with (release / change).open("a", encoding="utf-8") as f:
                f.write("\nDistribution acceptance test.\n")
            self.git(release, "add", "VERSION", str(change))
            self.git(release, "commit", "-qm", "Prepare the test release")
            self.cli(release, "update", host)
            self.assertNotEqual((host / change).read_bytes(), (release / change).read_bytes())
            self.cli(release, "update", host, "--apply")
            self.cli(release, "update", host, "--apply")
            self.assertEqual((host / change).read_bytes(), (release / change).read_bytes())
            self.assertEqual(instructions.read_text(), "# Project instructions\n")
            self.assertEqual(memory.read_text(), "Project-owned brief\n")
            self.assertEqual(json.loads(self.cli(host, "validate"))["roles"]["artist"]["effort"], "low")
