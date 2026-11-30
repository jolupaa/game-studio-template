"""Adversarial playtest contracts and release runs through the director commands."""

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import orchestration as orca
import release_gate

BUDGET = {"max_cases": 7, "max_actions": 90, "wall_seconds": 45, "memory_mib": 256, "output_kib": 128}
ARTIFACT = "build/game.bin"
RUN = "run_1"


def role(name, instances=1):
    return {"name": name, "instructions": ".studio/agents/role.md", "skills": [], "provider": "claude",
            "model": "sonnet", "effort": "medium", "max_instances": instances,
            "permissions": {"workspace_write": True, "local_commit": True}}


class Project(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.team = {key: role(key) for key in ("director", "qa", "adversarial", "developer")}
        self.settings = {"max_workers": 3, "max_retries": 1, "state_dir": ".studio/state",
                         "project_dir": "studio-project", "git": {"worker_commits": True},
                         "playtest_budget": dict(BUDGET)}
        self.git("init", "-q", "-b", "main")
        for key, value in (("user.name", "t"), ("user.email", "t@invalid"), ("commit.gpgsign", "false")):
            self.git("config", key, value)
        self.write(".gitignore", "/.studio/state/\n/build/\n/work/\n")
        self.write(".studio/managed.json", "{}\n")
        self.write(".studio/agents/role.md", "Role guide\n")
        self.write("studio-project/status.md", "Delivered\n")
        self.write("src/game.py", "speed = 1\n")
        self.candidate = self.commit("Candidate")
        self.write(ARTIFACT, "built game\n")
        self.digest = hashlib.sha256(b"built game\n").hexdigest()
        self.tasks, self.workers, self.created, self.started = [], [], [], []
        patches = (mock.patch.object(orca, "call", self.call),
                   mock.patch.object(orca, "model_args", lambda root, r: ["--agent", r["provider"]]))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True,
                              text=True).stdout.strip()

    def write(self, path, content):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def playtest(self, **changes):
        return {"candidate": self.candidate, "artifact": ARTIFACT, "artifact_sha256": self.digest,
                "trigger": "release", "phase": "discovery", **changes}

    def job(self, name="adversarial", **changes):
        job = dict.fromkeys(orca.FIELDS, "review")
        job.update(title=f"{name} review", role=name, writes=[f"studio-project/reviews/{name}"], deps=[])
        if name == "adversarial":
            job["playtest"] = self.playtest()
        job.update(changes)
        return job

    def call(self, root, *args, body=None, **_):
        command = args[1]
        if args[0] == "worktree":
            return {"worktree": {"id": "workspace", "path": str(self.root), "repoId": "repo"}}
        if command in ("run-create", "run-current"):
            return {"runId": RUN}
        if command == "task-list":
            return {"tasks": self.tasks}
        if command == "worker-list":
            return {"workers": self.workers}
        if command == "task-create":
            self.created.append(body)
            task = {"id": f"task_{len(self.created)}", "status": "ready", "spec": body,
                    "task_title": args[args.index("--task-title") + 1]}
            self.tasks.append(task)
            return {"taskId": task["id"]}
        if command == "worker-start":
            self.started.append(args)
            return {"dispatchId": "ctx_1"}
        raise AssertionError(args)

    def run_cli(self, *argv):
        parser = argparse.ArgumentParser()
        orca.register(parser.add_subparsers(dest="command"))
        return orca.operate(parser.parse_args(argv), self.root, self.team, self.settings)

    def start_run(self, *flags):
        return self.run_cli("run", "Ship the build", *flags)

    def add_task(self, job):
        path = self.root / ".studio/state/contract.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(job), encoding="utf-8")
        return self.run_cli("task", str(path))

    def state(self):
        return json.loads((self.root / ".studio/state/session.json").read_text())


class Contract(Project):
    def check(self, job):
        return orca.contract(job, self.team)

    def test_documented_contract_is_accepted(self):
        guide = Path(__file__).resolve().parents[2] / "docs/ORCHESTRATION.md"
        blocks = re.findall(r"```json\n(.+?)\n```", guide.read_text(), re.DOTALL)
        jobs = [json.loads(block) for block in blocks]
        job, = (job for job in jobs if job.get("role") == "adversarial")
        self.assertEqual("release", orca.contract(job, self.team)["playtest"]["trigger"])

    def test_adversarial_requires_playtest(self):
        self.assertEqual(self.playtest(), self.check(self.job())["playtest"])
        job = self.job()
        del job["playtest"]
        with self.assertRaisesRegex(ValueError, "playtest"):
            self.check(job)

    def test_other_roles_keep_the_previous_shape(self):
        self.assertNotIn("playtest", self.check(self.job("qa")))
        with self.assertRaisesRegex(ValueError, "playtest"):
            self.check(self.job("qa", playtest=self.playtest()))

    def test_typed_fields(self):
        bad = {
            "candidate": [self.candidate[:12], self.candidate.upper(), "HEAD", 1, None],
            "artifact": ["", ".", "/tmp/game", "../game", "build/../game", "build\\game", ".git/config",
                         "build/*", "C:/game", ".studio/state/x", 3],
            "artifact_sha256": [self.digest[:-1], self.digest.upper(), "x" * 64, None],
            "trigger": ["smoke", "Release", "", None, ["release"]],
            "phase": ["verify", "", None, {}],
        }
        for field, values in bad.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, field):
                    self.check(self.job(playtest=self.playtest(**{field: value})))
        extra = {**self.playtest(), "note": "x"}
        missing = self.playtest()
        del missing["phase"]
        for value in (extra, missing, [], "release", None):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "playtest"):
                self.check(self.job(playtest=value))

    def test_every_trigger_and_phase(self):
        for trigger in ("mechanic", "integration", "progression", "save", "physics", "economy",
                        "multiplayer", "architecture", "release", "defect"):
            for phase in ("discovery", "retest"):
                self.check(self.job(playtest=self.playtest(trigger=trigger, phase=phase)))

    def test_writes_cannot_overlap_the_candidate_file(self):
        for writes in ([ARTIFACT], ["build"], ["Build/Game.bin"], [ARTIFACT + "/notes"]):
            with self.subTest(writes=writes), self.assertRaisesRegex(ValueError, "artifact"):
                self.check(self.job(writes=writes))


class LiveCandidate(Project):
    def setUp(self):
        super().setUp()
        self.start_run()

    def refused(self, pattern, **changes):
        with self.assertRaisesRegex(ValueError, pattern):
            self.add_task(self.job(playtest=self.playtest(**changes)))
        self.assertEqual([], self.created)

    def test_candidate_must_be_a_commit_in_the_current_branch(self):
        self.refused("candidate", candidate="0" * 40)
        self.git("checkout", "-q", "-b", "side")
        other = self.commit("Unmerged")
        self.git("checkout", "-q", "main")
        self.refused("candidate", candidate=other)
        self.refused("candidate", candidate=self.git("rev-parse", "HEAD^{tree}"))

    def test_artifact_hash_and_presence(self):
        self.refused("artifact", artifact_sha256="0" * 64)
        self.refused("artifact", artifact="build/missing.bin")
        self.refused("artifact", artifact="build")

    @unittest.skipIf(os.name == "nt", "Needs symbolic links")
    def test_symlinks_are_refused(self):
        os.symlink("game.bin", self.root / "build/link.bin")
        os.symlink("build", self.root / "linked")
        self.write(".gitignore", "/.studio/state/\n/build/\n/linked\n")
        for artifact in ("build/link.bin", "linked/game.bin"):
            with self.subTest(artifact):
                self.refused("enlace", artifact=artifact)
        with self.assertRaisesRegex(ValueError, "artifact"):
            self.add_task(self.job(writes=["linked"]))

    def test_dispatch_checks_the_candidate_again(self):
        task = self.add_task(self.job())["taskId"]
        self.write(ARTIFACT, "rebuilt\n")
        with self.assertRaisesRegex(ValueError, "artifact"):
            self.run_cli("dispatch", task)
        self.assertEqual([], self.started)
        self.write(ARTIFACT, "built game\n")
        self.run_cli("dispatch", task)
        self.assertEqual(1, len(self.started))

    def test_dispatch_refuses_a_candidate_that_left_the_branch(self):
        self.commit("Later")
        task = self.add_task(self.job(playtest=self.playtest(candidate=self.git("rev-parse", "HEAD"))))
        self.git("reset", "-q", "--soft", "HEAD~1")
        with self.assertRaisesRegex(ValueError, "candidate"):
            self.run_cli("dispatch", task["taskId"])


class Prompt(Project):
    def setUp(self):
        super().setUp()
        self.start_run()

    def test_budget_and_read_only_artifact_path(self):
        self.add_task(self.job())
        spec = self.created[0]
        self.assertIn(json.dumps(BUDGET, sort_keys=True), spec)
        self.assertIn(str(self.root / ARTIFACT), spec)
        self.assertIn("read-only", spec)
        self.assertEqual(self.job(), orca.native_job({"id": "t", "spec": spec}))

    def test_tracked_artifact_needs_no_director_path(self):
        self.write("dist/game.bin", "built game\n")
        self.candidate = self.commit("Track the build")
        self.add_task(self.job(playtest=self.playtest(artifact="dist/game.bin")))
        self.assertNotIn(str(self.root / "dist/game.bin"), self.created[0])

    def test_untracked_artifact_gets_the_director_path(self):
        self.write("out/game.bin", "built game\n")
        self.add_task(self.job(playtest=self.playtest(artifact="out/game.bin")))
        self.assertIn(str(self.root / "out/game.bin"), self.created[0])

    def test_budget_is_required_and_positive(self):
        for budget in (None, {}, {"max_cases": 0}, {"max_cases": True}, {"max_cases": "5"}, [1]):
            with self.subTest(budget=budget):
                self.settings["playtest_budget"] = budget
                with self.assertRaisesRegex(ValueError, "playtest_budget"):
                    self.add_task(self.job())

    def test_other_roles_get_no_budget(self):
        del self.settings["playtest_budget"]
        self.add_task(self.job("qa"))
        self.assertNotIn("playtest", self.created[0].lower())

    def test_resubmitting_returns_the_same_task(self):
        first = self.add_task(self.job())["taskId"]
        self.assertEqual({"taskId": first, "reused": True}, self.add_task(self.job()))

    def test_instance_and_worker_caps(self):
        first = self.add_task(self.job(title="one", writes=["studio-project/a"]))["taskId"]
        second = self.add_task(self.job(title="two", writes=["studio-project/b"]))["taskId"]
        self.workers = [{"taskId": first, "dispatchId": "ctx_1", "state": "ready"}]
        with self.assertRaisesRegex(ValueError, "instancias del rol"):
            self.run_cli("dispatch", second)
        self.team["adversarial"]["max_instances"] = 2
        self.settings["max_workers"] = 1
        with self.assertRaisesRegex(ValueError, "workers del estudio"):
            self.run_cli("dispatch", second)


class ReleaseRun(Project):
    MANIFEST = "studio-project/releases/0.1.0.json"

    def finish(self, *flags):
        return self.run_cli("finish", *flags, str(self.root / "studio-project/status.md"))

    def test_ordinary_run_keeps_its_shape(self):
        self.start_run()
        self.assertEqual({"objective", "workspace", "run"}, set(self.state()))
        with mock.patch.object(release_gate, "require") as require:
            result = self.finish()
        require.assert_not_called()
        self.assertEqual({"run", "closed_locally", "record"}, set(result))

    def test_release_run_requires_a_manifest(self):
        self.start_run("--release-candidate")
        self.assertIs(True, self.state()["release_candidate"])
        with self.assertRaisesRegex(ValueError, "--release"):
            self.finish()
        self.assertTrue((self.root / ".studio/state/session.json").exists())

    def test_failed_gate_keeps_the_run_open(self):
        self.start_run("--release-candidate")
        with mock.patch.object(release_gate, "require",
                               side_effect=release_gate.ReleaseError("QA-1 is an open blocker")):
            with self.assertRaisesRegex(ValueError, "QA-1"):
                self.finish("--release", self.MANIFEST)
        self.assertTrue((self.root / ".studio/state/session.json").exists())
        self.assertFalse((self.root / f".studio/state/{RUN}.json").exists())

    def test_gate_runs_before_archive(self):
        self.start_run("--release-candidate")

        def require(root, manifest, **options):
            self.assertTrue((self.root / ".studio/state/session.json").exists())
            self.assertEqual((self.root, Path(self.MANIFEST)), (root, manifest))
            self.assertEqual({"run": RUN, "project_dir": "studio-project"}, options)
            return {"passed": True}

        with mock.patch.object(release_gate, "require", side_effect=require) as gate:
            result = self.finish("--release", self.MANIFEST)
        gate.assert_called_once()
        self.assertEqual(self.MANIFEST, result["release"])
        self.assertTrue((self.root / f".studio/state/{RUN}.json").exists())

    def test_release_flag_applies_to_any_run(self):
        self.start_run()
        with self.assertRaisesRegex(ValueError, "manifest"):
            self.finish("--release", self.MANIFEST)
        self.assertTrue((self.root / ".studio/state/session.json").exists())


if __name__ == "__main__":
    unittest.main()
