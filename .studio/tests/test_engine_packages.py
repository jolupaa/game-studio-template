"""Pruebas sin red de la preparación de paquetes de motor.

Solo se sustituye el límite externo (uvx, npm); los archivos son reales y temporales.
"""

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import engine_packages as packages

ADDON = b'bl_info = {\n    "name": "MCP for Blender",\n}\nADDON_PROTOCOL_VERSION = 16\n'
MANIFEST = "Packages/manifest.json"
STAGED = ".studio/state/engine-runtime/blender/blender_mcp.py"


class Runner:
    """Imita los efectos observables de uvx y npm."""

    def __init__(self, base: Path, *, fail=(), addon=ADDON, integrity=None):
        self.calls = []
        self.fail = set(fail)
        self.integrity = integrity or packages.GODOT_INTEGRITY
        self.source = base / "uv-cache/addon.py"
        self.source.parent.mkdir(parents=True, exist_ok=True)
        self.source.write_bytes(addon)
        self.npm_cache = base / "npm-cache"

    def __call__(self, argv, **options):
        argv = [Path(argv[0]).name, *argv[1:]]
        self.calls.append((argv, options))
        joined = " ".join(argv)
        if any(marker in joined for marker in self.fail):
            return subprocess.CompletedProcess(argv, 1, "", "network unreachable")
        out = ""
        if "get_bundled_addon_path" in joined:
            out = f"{self.source}\n"
        elif argv[:3] == ["npm", "config", "get"]:  # npm 12 lo rechaza para la caché
            return subprocess.CompletedProcess(argv, 1, "", "The cache option is protected")
        elif argv[:2] == ["npm", "exec"]:
            if "process.env.npm_config_cache" in joined:
                out = f"{self.npm_cache}\n"
            lock = self.npm_cache / "_npx/abc/package-lock.json"
            lock.parent.mkdir(parents=True, exist_ok=True)
            lock.write_text(json.dumps({"packages": {"node_modules/@coding-solo/godot-mcp": {
                "version": "0.1.1", "integrity": self.integrity}}}))
        return subprocess.CompletedProcess(argv, 0, out, "")

    def commands(self):
        return [" ".join(argv) for argv, _ in self.calls]


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "game"
        self.root.mkdir()
        self.home = self.base / "home"
        self.home.mkdir()
        env = {k: v for k, v in os.environ.items()
               if k not in ("UE_ENGINE_ROOT", "BLENDERMCP_ADDONS_DIR", "BLENDER_USER_ADDONS", "XDG_CONFIG_HOME")}
        env.update(HOME=str(self.home), USERPROFILE=str(self.home), APPDATA=str(self.home / "appdata"))
        for patcher in (
            patch.dict(os.environ, env, clear=True),
            patch.object(packages.shutil, "which", lambda name: f"/fake/bin/{name}"),
            patch.object(packages, "BLENDER_ADDON_SHA256", hashlib.sha256(ADDON).hexdigest()),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def file(self, name, content="", base=None):
        path = (base or self.root) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return path

    def unity(self, version="6000.5.3f1", dependencies=None):
        self.file("ProjectSettings/ProjectVersion.txt", f"m_EditorVersion: {version}\n")
        self.file(MANIFEST, json.dumps({"dependencies": dependencies or {"com.unity.ugui": "2.0.0"}}, indent=2) + "\n")

    def engine(self, *plugins):
        engine = self.base / "UE/Engine"
        for name in plugins:
            self.file(f"Plugins/Experimental/{name}/{name}.uplugin", "{}", base=engine)
        os.environ["UE_ENGINE_ROOT"] = str(engine.parent)

    def uproject(self, data=None, name="Game.uproject"):
        data = data or {"FileVersion": 3, "EngineAssociation": "5.9",
                        "Plugins": [{"Name": "ModelingToolsEditorMode", "Enabled": True}]}
        return self.file(name, json.dumps(data, indent="\t"))

    def snapshot(self):
        return {str(p.relative_to(self.base)): p.read_bytes() for p in self.base.rglob("*") if p.is_file()}


class PlanTests(Case):
    def test_project_without_engine_markers_needs_no_change(self):
        self.file(MANIFEST, '{"dependencies": {}}')
        self.assertEqual(packages.plan_packages(self.root), {})

    def test_unity_manifest_gains_the_pinned_bridge_and_keeps_other_dependencies(self):
        self.unity()
        changes = packages.plan_packages(self.root)
        self.assertEqual(list(changes), [MANIFEST])
        dependencies = json.loads(changes[MANIFEST])["dependencies"]
        self.assertEqual(dependencies["com.unity.ugui"], "2.0.0")
        self.assertEqual(dependencies["com.coplaydev.unity-mcp"],
                         "https://github.com/CoplayDev/unity-mcp.git?path=/MCPForUnity"
                         "#c14de1e6dc01ab42d2bb358730cff954bce0ce6b")
        self.file(MANIFEST, changes[MANIFEST])
        self.assertEqual(packages.plan_packages(self.root), {})

    def test_existing_unity_bridge_reference_is_preserved(self):
        self.unity(dependencies={"com.coplaydev.unity-mcp": "file:../fork"})
        self.assertEqual(packages.plan_packages(self.root), {})

    def test_unity_older_than_the_bridge_minimum_is_left_alone(self):
        self.unity(version="2020.3.48f1")
        self.assertEqual(packages.plan_packages(self.root), {})

    def test_malformed_unity_manifest_is_reported(self):
        self.unity()
        for content in ("{broken", "[]", '{"dependencies": []}'):
            self.file(MANIFEST, content)
            with self.assertRaisesRegex(ValueError, "manifest.json"):
                packages.plan_packages(self.root)

    def test_manifest_that_links_outside_the_project_is_rejected(self):
        self.unity()
        outside = self.file("outside.json", '{"dependencies": {}}', base=self.base)
        (self.root / MANIFEST).unlink()
        (self.root / MANIFEST).symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "fuera del proyecto"):
            packages.plan_packages(self.root)

    def test_unreal_enables_both_plugins_when_engine_descriptors_exist(self):
        self.engine("ModelContextProtocol", "AllToolsets")
        path = self.uproject()
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes().replace(b"\n", b"\r\n"))
        content = packages.plan_packages(self.root)["Game.uproject"]
        self.assertTrue(content.startswith(b"\xef\xbb\xbf{\r\n\t"))
        self.assertNotIn(b"\n", content.replace(b"\r\n", b""))
        plugins = {item["Name"]: item for item in json.loads(content.decode("utf-8-sig"))["Plugins"]}
        self.assertEqual(set(plugins), {"ModelingToolsEditorMode", "ModelContextProtocol", "AllToolsets"})
        self.assertEqual(plugins["AllToolsets"],
                         {"Name": "AllToolsets", "Enabled": True, "TargetAllowList": ["Editor"]})
        path.write_bytes(content)
        self.assertEqual(packages.plan_packages(self.root), {})

    def test_unreal_disabled_plugin_is_enabled_without_losing_its_settings(self):
        self.engine("ModelContextProtocol", "AllToolsets")
        self.uproject({"EngineAssociation": "5.9", "Plugins": [
            {"Name": "ModelContextProtocol", "Enabled": False, "SupportedTargetPlatforms": ["Linux"]},
            {"Name": "AllToolsets", "Enabled": True}]})
        data = json.loads(packages.plan_packages(self.root)["Game.uproject"])
        self.assertEqual(data["Plugins"][0],
                         {"Name": "ModelContextProtocol", "Enabled": True, "SupportedTargetPlatforms": ["Linux"]})
        self.assertEqual(len(data["Plugins"]), 2)

    def test_unreal_without_verifiable_plugins_is_not_edited(self):
        self.uproject()
        self.assertEqual(packages.plan_packages(self.root), {})
        self.engine("ModelContextProtocol")
        self.assertEqual(packages.plan_packages(self.root), {})

    def test_unreal_engine_is_found_through_the_linux_install_registry(self):
        self.engine("ModelContextProtocol", "AllToolsets")
        installed = os.environ.pop("UE_ENGINE_ROOT")
        self.file(".config/Epic/UnrealEngine/Install.ini", f"[Installations]\nUE_5.9={installed}\n", base=self.home)
        self.uproject()
        with patch.object(packages.sys, "platform", "linux"):
            self.assertIn("Game.uproject", packages.plan_packages(self.root))

    def test_engine_of_another_version_does_not_qualify_the_project(self):
        self.engine("ModelContextProtocol", "AllToolsets")
        self.file("UE/Engine/Build/Build.version", '{"MajorVersion": 5, "MinorVersion": 9}', base=self.base)
        self.uproject({"EngineAssociation": "5.3"})
        self.assertEqual(packages.plan_packages(self.root), {})

    def test_several_unreal_projects_are_ambiguous(self):
        self.engine("ModelContextProtocol", "AllToolsets")
        self.uproject()
        self.uproject(name="Other.uproject")
        self.assertEqual(packages.plan_packages(self.root), {})

    def test_malformed_uproject_is_reported(self):
        self.file("Game.uproject", '{"Plugins": {}}')
        with self.assertRaisesRegex(ValueError, "Game.uproject"):
            packages.plan_packages(self.root)


class PreviewTests(Case):
    def test_preview_runs_nothing_and_writes_nothing(self):
        self.unity()
        before = self.snapshot()
        with patch.object(packages.subprocess, "run", side_effect=AssertionError("no processes")):
            result = packages.preview_packages(self.root)
        self.assertEqual(self.snapshot(), before)
        json.dumps(result)
        self.assertEqual(result["project_changes"], [MANIFEST])
        commands = [" ".join(argv) for item in result["runtime"] for argv in item["commands"]]
        self.assertIn("uvx mcp-for-blender@2.3.3 --help", commands)
        self.assertTrue(any("@coding-solo/godot-mcp@0.1.1" in command for command in commands))
        self.assertTrue(any("mcpforunityserver==10.1.0" in command for command in commands))


class InstallTests(Case):
    def install(self, runner=None, **options):
        self.runner = runner or Runner(self.base)
        report = packages.install_packages(self.root, run=self.runner, **options)
        return {item["id"]: item for item in report["items"]}

    def test_default_install_caches_stdio_runtimes_and_stages_the_addon(self):
        items = self.install()
        self.assertEqual((self.root / STAGED).read_bytes(), ADDON)
        self.assertEqual(items["blender-runtime"]["status"], "ready")
        self.assertEqual(items["godot-runtime"]["status"], "ready")
        self.assertEqual(items["blender-addon"]["status"], "staged")
        self.assertNotIn("unity-runtime", items)
        self.assertFalse((self.home / ".config").exists())
        for argv, options in self.runner.calls:
            self.assertNotEqual(Path(options["cwd"]), self.root)
            self.assertEqual(options["env"]["DISABLE_TELEMETRY"], "true")
        self.assertNotIn("DISABLE_TELEMETRY", os.environ)

    def test_install_is_idempotent_and_does_not_write_project_manifests(self):
        self.unity()
        manifest = (self.root / MANIFEST).read_bytes()
        self.install()
        before = self.snapshot()
        items = self.install()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual((self.root / MANIFEST).read_bytes(), manifest)
        self.assertEqual(items["unity-runtime"]["status"], "ready")
        self.assertEqual(items["unity-bridge"]["status"], "pending-project-change")

    def test_applied_bridge_is_reported_as_waiting_for_the_editor(self):
        self.unity()
        self.file(MANIFEST, packages.plan_packages(self.root)[MANIFEST])
        self.assertEqual(self.install()["unity-bridge"]["status"], "needs-editor")

    def test_unverifiable_unreal_project_is_reported_as_manual(self):
        self.uproject()
        self.assertEqual(self.install()["unreal-bridge"]["status"], "manual")

    def test_failure_names_the_step_and_a_retry_and_keeps_other_results(self):
        with self.assertRaises(packages.ProvisionError) as caught:
            self.install(Runner(self.base, fail=["godot-mcp"]))
        message = str(caught.exception)
        self.assertIn("godot-runtime", message)
        self.assertIn("network unreachable", message)
        self.assertIn("engine_packages.py apply", message)
        items = {item["id"]: item["status"] for item in caught.exception.report["items"]}
        self.assertEqual(items["blender-runtime"], "ready")
        self.assertEqual(items["godot-runtime"], "failed")
        self.assertEqual(self.install()["godot-runtime"]["status"], "ready")

    def test_missing_launcher_is_actionable(self):
        with patch.object(packages.shutil, "which", lambda name: None):
            with self.assertRaisesRegex(packages.ProvisionError, "uvx.*PATH"):
                self.install()

    def test_unexpected_addon_contents_are_never_staged(self):
        with self.assertRaisesRegex(packages.ProvisionError, "SHA-256"):
            self.install(Runner(self.base, addon=b"tampered"))
        self.assertFalse((self.root / STAGED).exists())

    def test_unexpected_godot_integrity_fails(self):
        with self.assertRaisesRegex(packages.ProvisionError, "integridad"):
            self.install(Runner(self.base, integrity="sha512-other"))

    def test_user_addon_is_installed_into_the_newest_profile_only_on_opt_in(self):
        for version in ("4.5", "5.2"):
            (self.home / f".config/blender/{version}").mkdir(parents=True)
        with patch.object(packages.sys, "platform", "linux"):
            items = self.install(blender_user_addon=True)
            target = self.home / ".config/blender/5.2/scripts/addons/blender_mcp.py"
            self.assertEqual(target.read_bytes(), ADDON)
            self.assertEqual(items["blender-addon"]["status"], "needs-activation")
            self.assertIn(str(target), items["blender-addon"]["detail"])
            self.assertFalse((self.home / ".config/blender/4.5/scripts").exists())
            self.assertEqual(self.install(blender_user_addon=True)["blender-addon"]["status"], "present")

    def test_differing_addon_is_never_overwritten(self):
        addons = self.base / "addons"
        custom = ADDON + b"# local edit\n"
        for name in ("blender_mcp.py", "renamed.py", "fork/__init__.py"):
            with self.subTest(name=name):
                existing = self.file(f"{name}", custom, base=addons / name.replace("/", "-"))
                directory = addons / name.replace("/", "-")
                os.environ["BLENDERMCP_ADDONS_DIR"] = str(directory)
                items = self.install(blender_user_addon=True)
                self.assertEqual(items["blender-addon"]["status"], "conflict")
                self.assertEqual(existing.read_bytes(), custom)
                self.assertEqual([p for p in directory.rglob("*") if p.is_file()], [existing])

    def test_user_addon_without_a_blender_profile_stays_manual(self):
        with patch.object(packages.sys, "platform", "linux"):
            items = self.install(blender_user_addon=True)
        self.assertEqual(items["blender-addon"]["status"], "manual")
        self.assertFalse((self.home / ".config").exists())


class CommandTests(Case):
    def main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = packages.main([*argv, "--project", str(self.root)])
        return status, json.loads(out.getvalue())

    def test_plan_is_offline_and_apply_writes_the_manifest_and_prepares_runtimes(self):
        self.unity()
        before = self.snapshot()
        with patch.object(packages.subprocess, "run", side_effect=AssertionError("no processes")):
            status, result = self.main("plan")
        self.assertEqual((status, result["project_changes"]), (0, [MANIFEST]))
        self.assertEqual(self.snapshot(), before)
        runner = Runner(self.base)
        with patch.object(packages.subprocess, "run", runner):
            status, result = self.main("apply")
        self.assertEqual((status, result["project_changes"]), (0, [MANIFEST]))
        self.assertIn("com.coplaydev.unity-mcp", (self.root / MANIFEST).read_text())
        self.assertEqual({i["id"]: i for i in result["items"]}["unity-bridge"]["status"], "needs-editor")


if __name__ == "__main__":
    unittest.main()
