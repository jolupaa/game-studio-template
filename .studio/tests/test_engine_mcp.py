import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import engine_mcp
import lifecycle
from vendor import tomli

CLAUDE = ".mcp.json"
CODEX = ".codex/config.toml"
SERVERS = {
    "blender": {"command": "uvx", "args": ["mcp-for-blender@2.3.3"]},
    "unityMCP": {"url": "http://127.0.0.1:8080/mcp"},
    "unreal-mcp": {"url": "http://127.0.0.1:8000/mcp"},
    "godot": {"command": "npx", "args": ["-y", "@coding-solo/godot-mcp@0.1.1"]},
}


class EngineMcpTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        platform = patch.object(engine_mcp, "WINDOWS", False)
        platform.start()
        self.addCleanup(platform.stop)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)

    def apply(self):
        plan = engine_mcp.plan_mcp(self.root)
        for name, content in plan.items():
            self.write(name, content)
        return plan

    def servers(self, name):
        content = (self.root / name).read_bytes().decode("utf-8-sig")
        if name == CLAUDE:
            return json.loads(content)["mcpServers"]
        return engine_mcp.tomllib.loads(content)["mcp_servers"]

    def test_new_project_registers_four_engines_for_both_clients(self):
        plan = engine_mcp.plan_mcp(self.root)
        self.assertEqual(set(plan), {CLAUDE, CODEX})
        self.assertEqual(list(self.root.iterdir()), [], "planning must not write")
        self.apply()
        self.assertEqual(self.servers(CODEX), SERVERS)
        self.assertEqual(self.servers(CLAUDE), {
            "blender": {"type": "stdio", **SERVERS["blender"]},
            "UnityMCP": {"type": "http", **SERVERS["unityMCP"]},
            "unreal-mcp": {"type": "http", **SERVERS["unreal-mcp"]},
            "godot": {"type": "stdio", **SERVERS["godot"]},
        })
        self.assertEqual(engine_mcp.plan_mcp(self.root), {})

    def test_merge_preserves_unrelated_servers_settings_and_comments(self):
        self.write(CLAUDE, json.dumps({
            "other": {"keep": True},
            "mcpServers": {"docs": {"command": "docs", "env": {"TOKEN": "s3cret"}}},
        }))
        original = (
            '# mine\nmodel = "x"\n\n[mcp_servers.docs]\ncommand = "docs"\n'
            'note = """\n[mcp_servers.blender]\n"""\n'
        )
        self.write(CODEX, original)
        plan = self.apply()
        claude = json.loads(plan[CLAUDE])
        self.assertEqual(claude["other"], {"keep": True})
        self.assertEqual(claude["mcpServers"]["docs"]["env"], {"TOKEN": "s3cret"})
        self.assertTrue(plan[CODEX].decode().startswith(original))
        self.assertEqual(set(self.servers(CODEX)), {"docs", *SERVERS})
        self.assertEqual(engine_mcp.plan_mcp(self.root), {})

    def test_aliases_and_equivalent_servers_are_not_duplicated_or_rewritten(self):
        claude = {"mcpServers": {
            "Blender": {"command": "my-blender", "env": {"A": "b"}},
            "editor": {"type": "http", "url": "http://localhost:8080/mcp/"},
            "unreal-mcp-proxy": {"command": "proxy"},
            "gd": {"command": "npx", "args": ["@coding-solo/godot-mcp@0.0.9"]},
        }}
        self.write(CLAUDE, json.dumps(claude))
        self.write(CODEX, (
            '[mcp_servers.art]\ncommand = "uvx"\nargs = ["--from", "mcp-for-blender==2.0.0", "mcp-for-blender"]\n'
            '[mcp_servers.UnityMCP]\nurl = "http://127.0.0.1:9999/mcp"\nenabled = false\n'
            '[mcp_servers."unreal_mcp"]\nurl = "http://127.0.0.1:8100/mcp"\n'
            '[mcp_servers.godot-mcp]\ncommand = "node"\n'
        ))
        self.assertEqual(engine_mcp.plan_mcp(self.root), {})

    def test_only_missing_engines_are_added(self):
        self.write(CLAUDE, '{"mcpServers": {"blender": {"command": "custom"}}}')
        self.apply()
        self.assertEqual(self.servers(CLAUDE)["blender"], {"command": "custom"})
        self.assertEqual(set(self.servers(CLAUDE)), {"blender", "UnityMCP", "unreal-mcp", "godot"})

    def test_unchanged_client_is_omitted(self):
        self.apply()
        (self.root / CODEX).unlink()
        self.assertEqual(set(engine_mcp.plan_mcp(self.root)), {CODEX})

    def test_formatting_conventions_survive(self):
        self.write(CLAUDE, '{\r\n    "mcpServers": {}\r\n}\r\n')
        self.write(CODEX, b'\xef\xbb\xbfmodel = "x"\r\n')
        plan = self.apply()
        for content in plan.values():
            self.assertNotIn(b"\n", content.replace(b"\r\n", b""))
        self.assertIn(b'\r\n    "mcpServers"', plan[CLAUDE])
        self.assertTrue(plan[CODEX].startswith(b'\xef\xbb\xbfmodel = "x"\r\n'))
        self.assertEqual(engine_mcp.plan_mcp(self.root), {})

    def test_dotted_and_parent_table_forms_can_be_extended(self):
        for original in (
            'mcp_servers.docs.command = "docs"\n',
            '[mcp_servers]\ndocs = { command = "docs" }\n',
            'mcp_servers.blender.command = "b"',
        ):
            with self.subTest(original=original):
                self.write(CODEX, original)
                self.apply()
                self.assertGreaterEqual(set(self.servers(CODEX)), {"godot", "unreal-mcp"})

    def test_malformed_or_unextendable_config_fails_without_leaking(self):
        secret = "sk-DO-NOT-PRINT"
        cases = {
            CLAUDE: (
                '{"mcpServers": {"a": {"env": {"K": "%s"}}},}' % secret,
                '["%s"]' % secret,
                '{"mcpServers": ["%s"]}' % secret,
                '{"mcpServers": {"a": {"k": "%s"}, "a": {}}}' % secret,
                '{"x": NaN, "k": "%s"}' % secret,
                b"\xff\xfe",
            ),
            CODEX: (
                'k = "%s"\nbroken = [' % secret,
                'k = "%s"\nk = "again"' % secret,
                '[a]\nk = "%s"\n[a]' % secret,
                'mcp_servers = { a = { command = "%s" } }' % secret,
                'mcp_servers = {}\nk = "%s"' % secret,
                'mcp_servers = []\nk = "%s"' % secret,
                '"%s" = 1\n"%s" = 2' % (secret, secret),
                '["%s"]\n["%s"]' % (secret, secret),
                'mcp_servers = "%s"' % secret,
                '[[mcp_servers]]\nk = "%s"' % secret,
                'k = %s' % secret,
                b"\xff\xfe",
            ),
        }
        for name, contents in cases.items():
            for content in contents:
                with self.subTest(name=name, content=content):
                    self.write(name, content)
                    with self.assertRaises(engine_mcp.McpConfigError) as caught:
                        engine_mcp.plan_mcp(self.root)
                    self.assertIn(name, str(caught.exception))
                    self.assertNotIn(secret, str(caught.exception))
                    self.assertIsNone(caught.exception.__cause__)
                    self.assertTrue(caught.exception.__suppress_context__ or not caught.exception.__context__)
                    (self.root / name).unlink()

    def test_symlinked_config_is_rejected(self):
        self.write("elsewhere/config.toml", "")
        try:
            (self.root / ".codex").symlink_to(self.root / "elsewhere", target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertRaises(lifecycle.LifecycleError):
            engine_mcp.plan_mcp(self.root)

    def test_valid_existing_formats_are_kept_byte_for_byte(self):
        for original in (
            "",
            "# only a comment",
            'model = "x"\n\n\n',
            "list = [\n  1,  # one\n  2,\n]\n",
            "path = 'C:\\tools'\ntext = \"\"\"\nmcp_servers = {}\n\"\"\"\n",
            '[[profiles]]\nname = "a"\n[[profiles]]\nname = "b"\n',
            '[ mcp_servers . "my docs" ]\ncommand="docs"\n[mcp_servers."my docs".env]\nA="b"\n',
            "when = 1979-05-27T07:32:00Z\r\n[features]\r\nx = { y = true }\r\n",
        ):
            for parser in (engine_mcp.tomllib, tomli):
                with self.subTest(original=original, parser=parser.__name__), \
                        patch.object(engine_mcp, "tomllib", parser):
                    self.write(CODEX, original)
                    self.apply()
                    self.assertTrue((self.root / CODEX).read_bytes().startswith(original.encode()))
                    self.assertGreaterEqual(set(self.servers(CODEX)), set(SERVERS))
                    self.assertEqual(engine_mcp.plan_mcp(self.root), {})

    def test_vendored_fallback_rejects_without_leaking(self):
        secret = "sk-DO-NOT-PRINT"
        with patch.object(engine_mcp, "tomllib", tomli):
            for content in ('k = %s' % secret, 'mcp_servers = {}\nk = "%s"' % secret):
                with self.subTest(content=content):
                    self.write(CODEX, content)
                    with self.assertRaises(engine_mcp.McpConfigError) as caught:
                        engine_mcp.plan_mcp(self.root)
                    self.assertNotIn(secret, str(caught.exception))

    def test_parser_comes_from_stdlib_or_pinned_vendor_copy(self):
        expected = "tomllib" if sys.version_info >= (3, 11) else "vendor.tomli"
        self.assertEqual(engine_mcp.tomllib.__name__, expected)
        folder = Path(tomli.__file__).parent
        self.assertEqual(folder.parts[-3:], ("scripts", "vendor", "tomli"))
        self.assertIn("MIT License", (folder / "LICENSE").read_text(encoding="utf-8"))
        record = (folder / "VENDORED.md").read_text(encoding="utf-8")
        self.assertIn("2.3.0", record)
        for path in [*folder.glob("*.py"), folder / "LICENSE"]:
            content = path.read_bytes().replace(b"\r\n", b"\n")
            self.assertIn(f"{hashlib.sha256(content).hexdigest()}  {path.name}", record)
        for name in (*(p.name for p in folder.glob("*.py")), "LICENSE", "VENDORED.md", "py.typed"):
            self.assertTrue(lifecycle.distributed(f".studio/scripts/vendor/tomli/{name}"), name)

    def test_windows_runs_npx_through_cmd_for_both_clients(self):
        with patch.object(engine_mcp, "WINDOWS", True):
            self.apply()
            expected = {"command": "cmd", "args": ["/c", "npx", "-y", "@coding-solo/godot-mcp@0.1.1"]}
            self.assertEqual(self.servers(CLAUDE)["godot"], {"type": "stdio", **expected})
            self.assertEqual(self.servers(CODEX)["godot"], expected)
            self.assertEqual(self.servers(CODEX)["blender"], SERVERS["blender"])
            self.assertEqual(engine_mcp.plan_mcp(self.root), {})
        self.assertEqual(engine_mcp.plan_mcp(self.root), {}, "existing entries are never rewritten")

    @unittest.skipUnless(shutil.which("codex"), "Codex CLI unavailable")
    def test_codex_cli_reads_merged_config(self):
        self.write(CODEX, "# existing\n[mcp_servers.docs]\ncommand = 'docs'\nargs = [\n  'a',\n]\n")
        self.apply()
        home = self.root / "codex-home"
        home.mkdir()
        shutil.copyfile(self.root / CODEX, home / "config.toml")
        result = subprocess.run(
            [shutil.which("codex"), "mcp", "list", "--json"], cwd=home, capture_output=True, timeout=60,
            env={**os.environ, "HOME": str(home), "CODEX_HOME": str(home)},
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        listed = {}
        for server in json.loads(result.stdout):
            transport = server["transport"]
            listed[server["name"]] = {
                key: transport[key] for key in ("command", "args", "url") if transport.get(key) is not None
            }
        self.assertEqual(listed, {"docs": {"command": "docs", "args": ["a"]}, **SERVERS})


if __name__ == "__main__":
    unittest.main()
