"""Isolated tests for studio configuration and read-only launch checks."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

STUDIO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDIO / "scripts"))
import configuration as config


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.studio = self.root / ".studio"
        (self.studio / "local").mkdir(parents=True)
        (self.studio / "agents").mkdir()
        for filename in ("team.yaml", "settings.yaml"):
            shutil.copyfile(STUDIO / filename, self.studio / filename)
        for role in config.ROLE_NAMES:
            (self.studio / "agents" / f"{role}.md").write_text(role, encoding="utf-8")

    def override(self, filename, value):
        (self.studio / "local" / filename).write_text(json.dumps(value), encoding="utf-8")

    def test_loads_exact_roles_and_effective_targets(self):
        team, settings = config.load_config(self.root)
        expected = {
            "director": ("Game Director & Executive Producer", "gpt-6.2-astra", "high"),
            "designer": ("Game Designer", "opus", "medium"),
            "developer": ("Technical Director & Gameplay Developer", "sonnet", "medium"),
            "artist": ("Art & Content Director", "sonnet", "medium"),
            "qa": ("QA Engineer & Playtester", "gpt-6.2-sol", "medium"),
            "adversarial": ("Adversarial Playtester & Game Exploit Specialist", "gpt-6.2-astra", "high"),
        }
        providers = {"director": "codex", "designer": "claude", "developer": "claude", "artist": "claude",
                     "qa": "codex", "adversarial": "codex"}
        self.assertEqual(set(team), set(expected))
        for role, record in team.items():
            self.assertEqual((record["name"], record["model"], record["effort"]), expected[role])
            self.assertEqual(record["provider"], providers[role])
            self.assertEqual(record["instructions"], f".studio/agents/{role}.md")
            self.assertIn("permissions", record)
            self.assertIn("tools", record)
        self.assertEqual(team["director"]["max_instances"], 1)
        self.assertGreater(team["developer"]["max_instances"], 1)
        self.assertEqual(settings["max_workers"], 3)
        self.assertEqual(settings["state_dir"], ".studio/state")
        self.assertEqual(settings["project_dir"], "studio-project")

    def test_local_overrides_merge_objects_and_replace_lists(self):
        self.override("team.yaml", {"developer": {"effort": "high", "tools": ["git"]}})
        self.override("settings.yaml", {"max_workers": 4, "memory": {"enabled": False}})
        team, settings = config.load_config(self.root)
        self.assertEqual(team["developer"]["tools"], ["git"])
        self.assertEqual(team["developer"]["effort"], "high")
        self.assertEqual(team["designer"]["effort"], "medium")
        self.assertEqual(settings["max_workers"], 4)
        self.assertFalse(settings["memory"]["enabled"])
        self.assertEqual(settings["memory"]["scope"], "studio")

    def test_role_skills_are_distinct_and_overridable(self):
        self.override("team.yaml", {"qa": {"skills": ["custom-playtest"]}})
        team, _ = config.load_config(self.root)
        self.assertEqual(team["qa"]["skills"], ["custom-playtest"])
        self.assertEqual(len({tuple(role["skills"]) for role in team.values()}), 6)
        self.override("team.yaml", {"qa": {"skills": ["../outside"]}})
        with self.assertRaises(config.ConfigError):
            config.load_config(self.root)

    def test_rejects_invalid_settings(self):
        for invalid in (
            {"max_workers": 0},
            {"max_retries": True},
            {"task_timeout_minutes": 0},
            {"playtest_budget": {"max_cases": True}},
            {"playtest_budget": {"wall_seconds": 0}},
            {"playtest_budget": {"memory_mib": 8193}},
            {"playtest_budget": {"output_kib": -1}},
            {"playtest_budget": {"max_actions": 1025}},
            {"playtest_budget": {"requests": 1}},
            {"state_dir": "../outside"},
            {"project_dir": "/outside"},
            {"approval": {"allow_additional_cost": True}},
            {"git": {"auto_push": True}},
            {"review": {"unknown": False}},
            {"production": {"engine": 1}},
            {"production": {"target_platforms": ["web", "web"]}},
        ):
            with self.subTest(invalid=invalid):
                self.override("settings.yaml", invalid)
                with self.assertRaises(config.ConfigError):
                    config.load_config(self.root)

    def test_rejects_invalid_roles_and_targets(self):
        for invalid in (
            {"extra": {}},
            {"director": {"name": "Another director"}},
            {"director": {"max_instances": 2}},
            {"developer": {"instructions": ".studio/agents/director.md"}},
            {"artist": {"model": "Claude Sonnet"}},
            {"artist": {"effort": "extreme"}},
            {"qa": {"permissions": {"publish": True}}},
            {"qa": {"tools": "git"}},
        ):
            with self.subTest(invalid=invalid):
                self.override("team.yaml", invalid)
                with self.assertRaises(config.ConfigError):
                    config.load_config(self.root)

    def test_rejects_duplicate_keys_and_non_json_yaml(self):
        path = self.studio / "local/settings.yaml"
        for invalid in (
            '{"max_retries":1,"max_retries":2}',
            '{"max_retries": NaN}',
            '{"max_retries": 2,}',
            "max_retries: 1",
        ):
            with self.subTest(invalid=invalid):
                path.write_text(invalid, encoding="utf-8")
                with self.assertRaisesRegex(config.ConfigError, "local/settings.yaml"):
                    config.load_config(self.root)

    def test_rejects_broken_instructions_and_state_symlink(self):
        (self.studio / "state").symlink_to(self.root / "missing", target_is_directory=True)
        with self.assertRaisesRegex(config.ConfigError, "state"):
            config.load_config(self.root)
        (self.studio / "state").unlink()
        (self.studio / "agents/qa.md").unlink()
        with self.assertRaisesRegex(config.ConfigError, "agents/qa.md"):
            config.load_config(self.root)

    def test_overrides_production_preferences(self):
        self.override("settings.yaml", {"production": {"engine": "Godot", "target_platforms": ["web"]}})
        _, settings = config.load_config(self.root)
        self.assertEqual(settings["production"]["engine"], "Godot")
        self.assertEqual(settings["production"]["target_platforms"], ["web"])

    def test_factory_routes_claude_roles_natively_and_keeps_codex_roles(self):
        team, _ = config.load_config(self.root)
        for role in ("designer", "developer", "artist"):
            with self.subTest(role=role):
                self.assertEqual(team[role]["preferred"]["provider"], "claude")
                fallback = team[role]["fallback"]
                if fallback is not None:
                    self.assertEqual(fallback["provider"], "codex")
        for role, model, effort in (("director", "gpt-6.2-astra", "high"), ("qa", "gpt-6.2-sol", "medium")):
            with self.subTest(role=role):
                self.assertEqual(team[role]["provider"], "codex")
                self.assertEqual(team[role]["preferred"]["provider"], "codex")
                self.assertEqual((team[role]["model"], team[role]["effort"]), (model, effort))
                self.assertIsNone(team[role]["fallback"])
        self.assertEqual(config.PROVIDERS, {"claude", "codex"})

    def test_claude_can_be_selected_with_no_effort(self):
        self.override("team.yaml", {"artist": {"provider": "claude", "model": "opus", "effort": None}})
        team, _ = config.load_config(self.root)
        self.assertEqual(team["artist"]["model"], "opus")
        self.assertIsNone(team["artist"]["effort"])

    def test_each_role_can_switch_to_either_provider_without_editing_preferences(self):
        for provider, model in (("claude", "sonnet"), ("codex", "gpt-6.2-sol")):
            target = {"provider": provider, "model": model, "effort": "medium"}
            self.override("team.yaml", {role: target for role in config.ROLE_NAMES})
            team, _ = config.load_config(self.root)
            for entry in team.values():
                self.assertEqual({key: entry[key] for key in target}, target)

    def test_rejects_invalid_claude_targets_and_unknown_providers(self):
        for invalid in (
            {"artist": {"provider": "claude", "model": "Claude Opus", "effort": "medium"}},
            {"artist": {"provider": "claude", "model": "sonnet", "effort": "extreme"}},
            {"artist": {"provider": "retired-provider", "model": "sonnet", "effort": None}},
            {"artist": {"preferred": {"provider": "retired-provider", "label": "Claude Sonnet"}}},
            {"qa": {"provider": "codex", "model": "gpt-6.2-sol", "effort": None}},
        ):
            with self.subTest(invalid=invalid):
                self.override("team.yaml", invalid)
                with self.assertRaises(config.ConfigError):
                    config.load_config(self.root)


class ClaudeCatalogTests(unittest.TestCase):
    def test_initialize_reads_only_matching_catalog_and_public_model_fields(self):
        def respond(command, root, input_text):
            request = json.loads(input_text)
            self.assertEqual(request["type"], "control_request")
            self.assertEqual(request["request"], {"subtype": "initialize"})
            reply = {"type": "control_response", "response": {
                "request_id": request["request_id"], "subtype": "success", "response": {"models": [
                    {"value": "opus", "resolvedModel": "claude-opus-5-5",
                     "supportedEffortLevels": ["medium", "unexpected"], "description": "private"},
                    {"value": "sonnet"}, {"value": "invalid label"}, None,
                ]}}}
            unrelated = {"type": "control_response", "response": {
                "request_id": "other", "subtype": "success", "response": {"models": []}}}
            output = "\n".join(("diagnostic", json.dumps(unrelated), json.dumps(reply)))
            return subprocess.CompletedProcess(command, 0, output, "")

        with patch.object(config, "_run", side_effect=respond):
            self.assertEqual(config._claude_models("claude", Path(".")), {
                "opus": ["medium"], "claude-opus-5-5": ["medium"], "sonnet": [],
            })

    def test_unavailable_or_unsuccessful_initialize_returns_empty_catalog(self):
        error = {"type": "control_response", "response": {
            "subtype": "error", "request_id": "studio-catalog", "response": {"models": [{"value": "opus"}]}}}
        for result in (None, subprocess.CompletedProcess([], 1, "", ""),
                       subprocess.CompletedProcess([], 0, json.dumps(error), "")):
            with self.subTest(result=result), patch.object(config, "_run", return_value=result):
                self.assertEqual(config._claude_models("claude", Path(".")), {})


class DoctorTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        home = self.root / "codex-home"
        home.mkdir()
        (home / "models_cache.json").write_text(json.dumps({
            "identity": {"email": "private@example.test"},
            "models": [{
                "slug": "gpt-6.2-sol",
                "description": "private-token",
                "visibility": "list",
                "supported_reasoning_levels": [{"effort": "medium"}],
            }],
        }), encoding="utf-8")
        environment = patch.dict(os.environ, {"CODEX_HOME": str(home)}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        which = patch.object(config.shutil, "which", side_effect=self.which)
        which.start()
        self.addCleanup(which.stop)
        probe = patch.object(config, "_run", side_effect=self.probe)
        probe.start()
        self.addCleanup(probe.stop)
        live = patch.object(config, "_codex_app_models", return_value={})
        self.live = live.start()
        self.addCleanup(live.stop)
        claude_models = patch.object(
            config, "_claude_models", return_value={"opus": ["medium"], "sonnet": ["medium"]},
        )
        self.claude_models = claude_models.start()
        self.addCleanup(claude_models.stop)

    @staticmethod
    def which(tool):
        return f"/tools/{tool}" if tool in {"orca", "orca-ide", "codex", "claude", "gh", "git"} else None

    @staticmethod
    def probe(command, root):
        if command[0] is None:
            return None
        responses = {
            ("--version",): (0, "1.4.277"),
            ("status", "--environment", "local", "--json"): (0, '{"ok":true,"result":{"runtime":{"reachable":true},"caller":"private-token"}}'),
            ("agent", "installed", "--environment", "local", "--json"): (
                0, '{"ok":true,"result":{"agents":[{"id":"codex"},{"id":"claude","name":"private-token"}]}}',
            ),
            ("login", "status"): (0, "Logged in using ChatGPT"),
            ("auth", "status", "--json"): (
                0, '{"loggedIn":true,"authMethod":"claude.ai","apiProvider":"firstParty","subscriptionType":"pro","email":"private@example.test"}',
            ),
            ("auth", "status", "--no-refresh"): (0, "private-token"),
        }
        code, output = responses[tuple(command[1:])]
        return subprocess.CompletedProcess(command, code, output, "")

    def test_doctor_returns_only_safe_diagnostic_fields(self):
        report = config.doctor(self.root)
        self.assertTrue(report["orca"]["reachable"])
        self.assertEqual(report["orca"]["version"], "1.4.277")
        self.assertEqual(report["orca"]["agents"], ["claude", "codex"])
        self.assertEqual(report["codex"]["auth"], "chatgpt")
        self.assertEqual(report["codex"]["catalog_source"], "cache")
        self.assertEqual(report["codex"]["models"], {"gpt-6.2-sol": ["medium"]})
        self.assertEqual(set(report), {"orca", "codex", "claude", "gh", "tools"})
        self.assertEqual(report["claude"]["auth"], "subscription")
        self.assertEqual(report["claude"]["models"], {"opus": ["medium"], "sonnet": ["medium"]})
        self.assertEqual(report["gh"]["auth"], "authenticated")
        self.assertNotIn("private", json.dumps(report))
        self.assertNotIn(str(self.root), json.dumps(report))

    def test_doctor_prefers_live_catalog(self):
        self.live.return_value = {"gpt-6.2-astra": ["high"]}
        report = config.doctor(self.root)
        self.assertEqual(report["codex"]["catalog_source"], "app-server")
        self.assertEqual(report["codex"]["models"], {"gpt-6.2-astra": ["high"]})

    def test_launch_checks_subscription_and_exact_model_effort(self):
        result = config.validate_launch(self.root, "codex", "gpt-6.2-sol", "medium")
        self.assertEqual(result["auth"], "chatgpt")
        with self.assertRaisesRegex(config.ConfigError, "catálogo"):
            config.validate_launch(self.root, "codex", "gpt-6.2-sol", "ultra")
        with patch.dict(os.environ, {"OPENAI_API_KEY": "private-token"}):
            with self.assertRaisesRegex(config.ConfigError, "suscripción") as failure:
                config.validate_launch(self.root, "codex", "gpt-6.2-sol", "medium")
            self.assertNotIn("private-token", str(failure.exception))
        with self.assertRaises(config.ConfigError):
            config.validate_launch(self.root, "retired-provider", "sonnet", None)

    def claude_status(self, status):
        def probe(command, root):
            if command[1:] == ["auth", "status", "--json"]:
                return subprocess.CompletedProcess(command, 0, json.dumps(status), "")
            return self.probe(command, root)
        return patch.object(config, "_run", side_effect=probe)

    def test_claude_launch_checks_subscription_catalog_and_effort(self):
        result = config.validate_launch(self.root, "claude", "opus", "medium")
        self.assertEqual(result["provider"], "claude")
        self.assertEqual(result["auth"], "subscription")
        self.assertEqual(result["catalog_source"], "claude initialize")
        self.assertEqual((result["model"], result["effort"]), ("opus", "medium"))
        self.assertEqual(config.validate_launch(self.root, "claude", "sonnet", "medium")["model"], "sonnet")
        self.assertTrue(self.claude_models.called)

    def test_claude_launch_permits_null_effort(self):
        result = config.validate_launch(self.root, "claude", "sonnet", None)
        self.assertIsNone(result["effort"])
        self.assertEqual(result["auth"], "subscription")

    def test_claude_launch_rejects_absent_model_and_unadvertised_effort(self):
        with self.assertRaises(config.ConfigError):
            config.validate_launch(self.root, "claude", "haiku", "medium")
        with self.assertRaises(config.ConfigError):
            config.validate_launch(self.root, "claude", "opus", "max")
        self.claude_models.return_value = {}
        with self.assertRaises(config.ConfigError):
            config.validate_launch(self.root, "claude", "opus", "medium")

    def test_claude_launch_rejects_api_key_environment(self):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "private-token"}):
            self.assertNotEqual(config.doctor(self.root)["claude"]["auth"], "subscription")
            with self.assertRaises(config.ConfigError) as failure:
                config.validate_launch(self.root, "claude", "opus", "medium")
            self.assertNotIn("private-token", str(failure.exception))

    def test_claude_launch_accepts_paid_subscriptions(self):
        signed_in = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty"}
        for plan in ("pro", "max", "team", "enterprise"):
            with self.subTest(plan=plan), self.claude_status({**signed_in, "subscriptionType": plan}):
                self.assertEqual(config.doctor(self.root)["claude"]["auth"], "subscription")
                self.assertEqual(config.validate_launch(self.root, "claude", "opus", "medium")["auth"], "subscription")

    def test_claude_launch_rejects_wrong_provider_or_auth(self):
        signed_in = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", "subscriptionType": "pro"}
        for status in (
            {**signed_in, "subscriptionType": "free"},
            {**signed_in, "subscriptionType": "unknown"},
            {key: value for key, value in signed_in.items() if key != "subscriptionType"},
            {**signed_in, "apiProvider": "bedrock"},
            {**signed_in, "apiProvider": "vertex"},
            {key: value for key, value in signed_in.items() if key != "apiProvider"},
            {**signed_in, "authMethod": "api_key"},
            {**signed_in, "loggedIn": False},
        ):
            with self.subTest(status=status), self.claude_status(status):
                self.assertNotEqual(config.doctor(self.root)["claude"]["auth"], "subscription")
                with self.assertRaises(config.ConfigError):
                    config.validate_launch(self.root, "claude", "opus", "medium")

    def test_claude_launch_requires_the_orca_agent(self):
        def probe(command, root):
            if command[1:] == ["agent", "installed", "--environment", "local", "--json"]:
                return subprocess.CompletedProcess(command, 0, '{"ok":true,"result":{"agents":[{"id":"codex"}]}}', "")
            return self.probe(command, root)
        with patch.object(config, "_run", side_effect=probe):
            with self.assertRaises(config.ConfigError):
                config.validate_launch(self.root, "claude", "opus", "medium")
            self.assertEqual(config.validate_launch(self.root, "codex", "gpt-6.2-sol", "medium")["auth"], "chatgpt")


if __name__ == "__main__":
    unittest.main()
