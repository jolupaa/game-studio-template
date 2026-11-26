import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import integrations


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        parser = argparse.ArgumentParser()
        integrations.register(parser.add_subparsers(required=True))
        self.parser = parser

    def file(self, name, content=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
        return path

    def call(self, *argv):
        args = self.parser.parse_args(["integrations", *map(str, argv)])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = args.handler(args)
        return status, out.getvalue(), err.getvalue()

    def detect(self, name=None, *options):
        argv = ["detect", *([name] if name else []), "--project", self.root, "--json"]
        status, out, err = self.call(*argv, *options)
        self.assertEqual(status, 0, err)
        return {item["id"]: item for item in json.loads(out)}

    def command(self, adapter, action, *options, project=None, executable=None):
        return self.call(
            "command", adapter, action, "--project", project or self.root,
            "--executable", executable or sys.executable, "--json", *options,
        )

    def test_local_image_generation_plans_literal_prompt_and_preserves_existing_output(self):
        model = self.file("models/sample.safetensors")
        options = ["--input", str(model), "--prompt", "Blue sky with clouds", "--output", "preview.png"]
        code, out, error = self.command("sd-cli", "generate", *options)
        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(out)["argv"][1:],
                         ["-m", str(model), "-p", "Blue sky with clouds", "-o", str(self.root / "preview.png")])
        self.file("preview.png", b"existing")
        self.assertNotEqual(self.command("sd-cli", "generate", *options)[0], 0)

    def test_detects_markers_versions_and_ignores_mcp_credentials(self):
        self.file("ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 6000.0.42f1\n")
        self.file("project.godot", 'config_version=5\n[application]\n[rendering]\nconfig/features=PackedStringArray("4.3", "GL Compatibility")\n')
        self.file("Example.uproject", '{"EngineAssociation":"5.5"}')
        self.file("asset.blend", b"BLENDER-v402")
        self.file("CMakeLists.txt")
        self.file(".mcp.json", '{"mcpServers":{"editor":{"env":{"TOKEN":"secret"}}}}')
        rows = self.detect()
        self.assertEqual(rows["unity"]["projects"][0]["version"], "6000.0.42f1")
        self.assertEqual(rows["godot"]["projects"][0]["version"], "4.3")
        self.assertEqual(rows["unreal"]["projects"][0]["version"], "5.5")
        self.assertEqual(rows["blender"]["projects"][0]["version"], "4.2")
        self.assertEqual(rows["cmake"]["projects"][0]["path"], str(self.root / "CMakeLists.txt"))
        self.assertEqual(rows["mcp"]["projects"][0]["servers"], ["editor"])
        self.assertNotIn("secret", json.dumps(rows))

    def test_uses_matching_unity_hub_version(self):
        self.file("ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 6000.0.42f1\n")
        versions = [("6000.0.99f1", self.root / "other"), ("6000.0.42f1", Path(sys.executable))]
        with patch.object(integrations, "unity_installations", return_value=versions), patch.dict(os.environ, {}, clear=True):
            row = self.detect("unity")["unity"]
        self.assertEqual(Path(row["executable"]), Path(sys.executable).absolute())
        self.assertEqual(row["version"], "6000.0.42f1")

    @unittest.skipIf(os.name == "nt", "PATH distingue mayúsculas en esta prueba")
    def test_unity_prefers_hub_and_ignores_lowercase_client_in_path(self):
        client = self.file("bin/unity")
        client.chmod(0o755)
        editor = self.file("bin/Unity")
        editor.chmod(0o755)
        with patch.dict(os.environ, {"PATH": str(client.parent)}, clear=True):
            with patch.object(integrations, "unity_installations", return_value=[("6000.5.3f1", Path(sys.executable))]):
                row = self.detect("unity")["unity"]
                self.assertEqual(Path(row["executable"]), Path(sys.executable).absolute())
            editor.unlink()
            with patch.object(integrations, "unity_installations", return_value=[]):
                self.assertFalse(self.detect("unity")["unity"]["available"])

    @unittest.skipIf(os.name == "nt", "El ejecutable temporal usa shebang POSIX")
    def test_detection_uses_path_and_probes_real_process_only_on_request(self):
        tool = self.file("bin/godot", "#!/bin/sh\nprintf '%s\\n' '4.3.stable'\n")
        tool.chmod(0o755)
        with patch.dict(os.environ, {"PATH": str(tool.parent)}, clear=True):
            row = self.detect("godot")["godot"]
            self.assertTrue(row["available"])
            self.assertEqual(row["executable"], str(tool))
            self.assertIsNone(row["version"])
            self.assertEqual(self.detect("godot", "--probe")["godot"]["version"], "4.3.stable")
            self.assertFalse(self.detect("ffprobe")["ffprobe"]["available"])

    def test_godot_export_uses_literal_argv_and_never_launches(self):
        self.file("project.godot")
        self.file("export_presets.cfg", '[preset.0]\nname="Linux Demo"\n')
        path = self.root / "my game & test.x86_64"
        with patch.object(integrations.subprocess, "run", side_effect=AssertionError("process launched")):
            status, out, err = self.command("godot", "build", "--preset", "Linux Demo", "--output", path)
        self.assertEqual(status, 0, err)
        result = json.loads(out)
        self.assertEqual(result["cwd"], str(self.root))
        self.assertEqual(result["argv"][1:], ["--headless", "--path", str(self.root), "--export-release", "Linux Demo", str(path)])
        self.assertFalse(path.exists())

    def test_godot_export_requires_named_preset(self):
        self.file("project.godot")
        self.file("export_presets.cfg", '[preset.0]\nname="Windows Desktop"\n')
        status, _, err = self.command("godot", "build", "--preset", "Linux", "--output", "game.x86_64")
        self.assertEqual(status, 2)
        self.assertIn("no se encontró el preset", err)

    def test_unreal_requires_specific_descriptor_if_multiple(self):
        first = self.file("A.uproject", "{}")
        self.file("B.uproject", "{}")
        status, _, err = self.command("unreal", "open")
        self.assertEqual(status, 2)
        self.assertIn("varios", err)
        status, out, err = self.command("unreal", "open", project=first)
        self.assertEqual(status, 0, err)
        self.assertEqual(json.loads(out)["argv"][-1], str(first))

    def test_unreal_uses_engine_metadata_and_plans_uat_without_starting_it(self):
        descriptor = self.file("Game.uproject", "{}")
        self.file("Engine/Build/Build.version", '{"MajorVersion":5,"MinorVersion":5,"PatchVersion":1}')
        script = self.file("Engine/Build/BatchFiles/RunUAT.bat" if os.name == "nt" else "Engine/Build/BatchFiles/RunUAT.sh")
        with patch.dict(os.environ, {"STUDIO_UNREAL_ROOT": str(self.root)}):
            row = self.detect("unreal", "--executable", sys.executable)["unreal"]
            status, out, err = self.command("unreal", "build", "--platform", "Linux", "--output", "build folder")
        self.assertEqual(row["version"], "5.5.1")
        self.assertEqual(status, 0, err)
        argv = json.loads(out)["argv"]
        self.assertEqual(argv[:3], [str(script), "BuildCookRun", f"-project={descriptor}"])
        self.assertIn(f"-archivedirectory={self.root / 'build folder'}", argv)

    def test_blender_import_plans_factory_scene_and_preserves_paths(self):
        source = self.file("model & preview.glb")
        output = self.root / "model & preview.blend"
        status, out, err = self.command("blender", "import", "--input", source, "--output", output)
        self.assertEqual(status, 0, err)
        argv = json.loads(out)["argv"]
        self.assertIn("--factory-startup", argv)
        self.assertTrue(Path(argv[argv.index("--python") + 1]).is_file())
        self.assertEqual(argv[-3:], ["--", str(source), str(output)])
        self.assertFalse(output.exists())

    @unittest.skipUnless(shutil.which("ffprobe"), "ffprobe no está instalado")
    def test_detects_real_ffprobe_version_when_installed(self):
        row = self.detect("ffprobe", "--probe", "--executable", shutil.which("ffprobe"))["ffprobe"]
        self.assertTrue(row["available"])
        self.assertRegex(row["version"], r"^ffprobe version \S+")

    def test_unity_tests_capture_results_without_quit(self):
        self.file("ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 6000.0.42f1\n")
        status, out, err = self.command("unity", "test", "--output", "test result.xml")
        self.assertEqual(status, 0, err)
        argv = json.loads(out)["argv"]
        self.assertIn("-runTests", argv)
        self.assertNotIn("-quit", argv)
        self.assertEqual(argv[argv.index("-testResults") + 1], str(self.root / "test result.xml"))

    def test_build_refuses_missing_engine_and_incomplete_parameters(self):
        self.file("project.godot")
        status, _, err = self.command("godot", "build", executable=self.root / "missing")
        self.assertEqual(status, 2)
        self.assertIn("ejecutable", err)
        status, _, err = self.command("godot", "build")
        self.assertEqual(status, 2)
        self.assertIn("--preset", err)


if __name__ == "__main__":
    unittest.main()
