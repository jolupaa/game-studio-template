"""Pruebas de la CLI en repositorios Git temporales."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


LIFECYCLE = Path(__file__).resolve().parents[1] / "scripts" / "lifecycle.py"
CLI = """\
import argparse
import lifecycle

parser = argparse.ArgumentParser()
lifecycle.register(parser.add_subparsers(required=True))
args = parser.parse_args()
raise SystemExit(args.handler(args))
"""


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        self.source = self.base / "plantilla"
        self.source.mkdir()
        self.target = self.base / "mi juego"
        self.git(self.source, "init", "--quiet")
        self.git(self.source, "config", "core.autocrlf", "false")
        for name, content in {
            "VERSION": "1.0.0\n",
            "README.md": "# Plantilla\n",
            "AGENTS.md": "# Agentes\n",
            "CHANGELOG.md": "# Cambios\n",
            "orca.yaml": "defaultTabs:\n  - title: Estudio\n",
            ".gitignore": "*.tmp\n",
            ".studio/scripts/studio.py": CLI,
            ".studio/team.yaml": "team: []\n",
            ".studio/settings.yaml": "settings: {}\n",
            "docs/INSTALLATION.md": "# Instalación\n",
            "docs/UPDATING.md": "# Actualización\n",
            ".studio/workflows/antiguo.md": "Versión inicial\n",
        }.items():
            self.write(self.source, name, content)
        shutil.copyfile(LIFECYCLE, self.source / ".studio/scripts/lifecycle.py")
        self.commit_source()

    def git(self, root, *args, check=True):
        return subprocess.run(
            ["git", "-C", str(root), *args], check=check, capture_output=True, text=True,
        )

    def write(self, root, name, content):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))

    def commit_source(self):
        self.git(self.source, "add", "-A")
        self.git(
            self.source, "-c", "user.name=Pruebas", "-c", "user.email=pruebas@example.com",
            "commit", "--quiet", "-m", "Distribución de prueba",
        )

    def run_cli(self, *args, source=None, cwd=None, success=True):
        entry = (source or self.source) / ".studio/scripts/studio.py"
        result = subprocess.run(
            [sys.executable, "-B", str(entry), *map(str, args)], cwd=cwd or self.base,
            capture_output=True, text=True, encoding="utf-8",
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def manifest(self):
        return json.loads((self.target / ".studio/managed.json").read_text(encoding="utf-8"))

    def test_init_peeks_then_creates_new_repo_and_is_idempotent(self):
        self.write(self.source, ".studio/local/secreto", "local")
        self.write(self.source, ".studio/scripts/__pycache__/cache.pyc", "cache")
        self.commit_source()
        self.write(self.source, ".studio/scripts/sin_commit.py", "sin commit")
        self.write(self.source, ".studio/settings.yaml", "settings: elaboración local\n")
        self.run_cli("init", self.target)
        self.assertFalse(self.target.exists())
        self.run_cli("init", self.target, "--apply")
        self.assertTrue((self.target / ".git").is_dir())
        self.assertTrue((self.target / "studio-project/brief.md").is_file())
        self.assertTrue((self.target / "studio-project/status.md").is_file())
        self.assertFalse((self.target / ".studio/local/secreto").exists())
        self.assertFalse((self.target / ".studio/scripts/__pycache__").exists())
        self.assertFalse((self.target / ".studio/scripts/sin_commit.py").exists())
        self.assertEqual(self.manifest()["version"], "1.0.0")
        self.assertEqual(
            self.manifest()["files"][".studio/settings.yaml"],
            hashlib.sha256(b"settings: {}\n").hexdigest(),
        )
        marker = self.target / ".studio/managed.json"
        before = marker.stat().st_mtime_ns
        self.run_cli("init", self.target, "--apply")
        self.assertEqual(marker.stat().st_mtime_ns, before)

    def test_init_requires_explicit_target_when_run_inside_source_or_clone(self):
        self.run_cli("init", "--apply", cwd=self.source, success=False)
        self.assertFalse((self.source / ".studio/managed.json").exists())
        self.git(self.base, "clone", "--quiet", str(self.source), str(self.target))
        self.run_cli("init", ".", "--apply", source=self.target, cwd=self.target)
        self.assertEqual(self.manifest()["version"], "1.0.0")

    def test_init_defaults_to_cwd_in_a_separate_project(self):
        self.target.mkdir()
        self.run_cli("init", "--apply", cwd=self.target)
        self.assertTrue((self.target / ".git").is_dir())

    def test_init_accepts_clone_with_crlf_checkout(self):
        self.git(self.base, "clone", "--quiet", "-c", "core.autocrlf=true", str(self.source), str(self.target))
        settings = self.target / ".studio/settings.yaml"
        self.assertEqual(settings.read_bytes(), b"settings: {}\r\n")
        self.run_cli("init", self.target, "--apply")
        self.assertEqual(settings.read_bytes(), b"settings: {}\r\n")
        self.write(self.source, "VERSION", "1.1.0\n")
        self.write(self.source, ".studio/settings.yaml", "settings: {updated: true}\n")
        self.commit_source()
        self.run_cli("update", self.target, "--apply")
        self.assertEqual(settings.read_bytes(), b"settings: {updated: true}\r\n")

    def test_install_preserves_project_files_and_detects_engine(self):
        self.target.mkdir()
        self.git(self.target, "init", "--quiet")
        for name in ("README.md", "AGENTS.md", "orca.yaml", "VERSION", "CHANGELOG.md"):
            self.write(self.target, name, "contenido del juego\n")
        self.write(self.target, ".gitignore", "export/\n!/.studio/state/\n")
        self.write(self.target, "project.godot", "config_version=5\n")
        self.write(self.target, "studio-project/brief.md", "memoria previa\n")
        self.run_cli("install", self.target)
        self.assertFalse((self.target / ".studio").exists())
        self.assertIn("Godot", self.run_cli("install", self.target, "--apply"))
        for name in ("README.md", "AGENTS.md", "orca.yaml", "VERSION", "CHANGELOG.md"):
            self.assertEqual((self.target / name).read_bytes(), b"contenido del juego\n")
        self.assertEqual((self.target / "studio-project/brief.md").read_bytes(), b"memoria previa\n")
        self.assertIn("Godot", (self.target / "studio-project/status.md").read_text())
        ignore = self.target / ".gitignore"
        self.assertTrue(ignore.read_bytes().startswith(b"export/\n!/.studio/state/\n"))
        for directory in (".studio/local", ".studio/state"):
            self.git(self.target, "check-ignore", "--no-index", f"{directory}/prueba")
        previous_ignore = ignore.read_bytes()
        self.run_cli("install", self.target, "--apply")
        self.assertEqual(ignore.read_bytes(), previous_ignore)

    def test_updates_pristine_files_and_keeps_independent_customizations(self):
        self.run_cli("init", self.target, "--apply")
        self.write(self.target, ".studio/team.yaml", "personalizado\n")
        self.write(self.target, "studio-project/status.md", "estado real\n")
        self.write(self.target, ".studio/state/datos.json", '{"local": true}')
        self.write(self.target, "README.md", "mi portada\n")
        self.write(self.source, "VERSION", "1.1.0\n")
        self.write(self.source, "README.md", "portada nueva\n")
        self.write(self.source, ".studio/settings.yaml", "settings: {new: yes}\n")
        self.write(self.source, ".studio/workflows/nuevo.md", "Nuevo\n")
        (self.source / ".studio/workflows/antiguo.md").unlink()
        self.commit_source()
        self.run_cli("update", self.target)
        self.assertEqual(self.manifest()["version"], "1.0.0")
        self.run_cli("update", self.target, "--apply")
        self.assertEqual(self.manifest()["version"], "1.1.0")
        self.assertEqual((self.target / ".studio/settings.yaml").read_bytes(), b"settings: {new: yes}\n")
        self.assertEqual((self.target / ".studio/team.yaml").read_bytes(), b"personalizado\n")
        self.assertEqual((self.target / "studio-project/status.md").read_bytes(), b"estado real\n")
        self.assertEqual((self.target / ".studio/state/datos.json").read_bytes(), b'{"local": true}')
        self.assertEqual((self.target / "README.md").read_bytes(), b"mi portada\n")
        self.assertTrue((self.target / ".studio/workflows/nuevo.md").exists())
        self.assertFalse((self.target / ".studio/workflows/antiguo.md").exists())
        self.assertIn("Sin cambios", self.run_cli("update", self.target, "--apply"))

    def test_conflict_prevents_all_writes_until_resolved(self):
        self.run_cli("init", self.target, "--apply")
        self.write(self.target, ".studio/team.yaml", "mi equipo\n")
        self.write(self.source, "VERSION", "2.0.0\n")
        self.write(self.source, ".studio/team.yaml", "otro equipo\n")
        self.write(self.source, ".studio/workflows/nuevo.md", "Nuevo\n")
        self.commit_source()
        for flags in ((), ("--apply",)):
            output = self.run_cli("update", self.target, *flags, success=False)
            self.assertIn(".studio/team.yaml", output)
            self.assertFalse((self.target / ".studio/workflows/nuevo.md").exists())
            self.assertEqual(self.manifest()["version"], "1.0.0")
        self.write(self.target, ".studio/team.yaml", "otro equipo\n")
        self.run_cli("update", self.target, "--apply")
        self.assertEqual(self.manifest()["version"], "2.0.0")

    def test_rejects_downgrade_and_manifest_path_escape(self):
        self.run_cli("init", self.target, "--apply")
        self.write(self.source, "VERSION", "0.9.0\n")
        self.commit_source()
        self.assertIn("anterior", self.run_cli("update", self.target, "--apply", success=False))
        manifest = self.manifest()
        manifest["files"]["../fuera"] = hashlib.sha256(b"intacto").hexdigest()
        self.write(self.target, ".studio/managed.json", json.dumps(manifest))
        self.write(self.base, "fuera", "intacto")
        self.run_cli("update", self.target, "--apply", success=False)
        self.assertEqual((self.base / "fuera").read_bytes(), b"intacto")

    def test_rejects_interrupted_operation(self):
        self.run_cli("init", self.target, "--apply")
        (self.target / ".studio/lifecycle-pending").mkdir()
        self.assertIn("interrumpida", self.run_cli("update", self.target, "--apply", success=False))

    def test_rejects_local_state_already_tracked_by_git(self):
        self.target.mkdir()
        self.git(self.target, "init", "--quiet")
        self.write(self.target, ".studio/local/datos.json", "{}")
        self.git(self.target, "add", "-f", ".studio/local/datos.json")
        self.run_cli("install", self.target, success=False)
        self.run_cli("install", self.target, "--apply", success=False)
        self.assertFalse((self.target / ".studio/managed.json").exists())
        self.assertEqual((self.target / ".studio/local/datos.json").read_bytes(), b"{}")

    def test_installed_project_cannot_serve_as_a_distribution(self):
        self.run_cli("init", self.target, "--apply")
        self.git(self.target, "add", "-A")
        self.git(
            self.target, "-c", "user.name=Pruebas", "-c", "user.email=pruebas@example.com",
            "commit", "--quiet", "-m", "Juego inicial",
        )
        other = self.base / "otro"
        self.run_cli("init", other, "--apply", source=self.target, success=False)
        self.assertFalse(other.exists())

    def test_rolls_back_if_nested_gitignore_unignores_local_state(self):
        self.target.mkdir()
        self.git(self.target, "init", "--quiet")
        self.write(self.target, ".gitignore", "export/")
        self.write(self.target, ".studio/.gitignore", "!/state/\n")
        self.run_cli("install", self.target, "--apply", success=False)
        self.assertEqual((self.target / ".gitignore").read_bytes(), b"export/")
        self.assertFalse((self.target / ".studio/scripts").exists())
        self.assertFalse((self.target / "studio-project").exists())
        self.assertFalse((self.target / ".studio/lifecycle-pending").exists())

    def test_rejects_link_in_target_path(self):
        self.target.mkdir()
        self.git(self.target, "init", "--quiet")
        outside = self.base / "fuera"
        outside.mkdir()
        try:
            (self.target / ".studio").symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"Enlaces simbólicos no disponibles: {exc}")
        self.run_cli("install", self.target, "--apply", success=False)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse((self.target / "studio-project").exists())


if __name__ == "__main__":
    unittest.main()
