import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import orchestration as orca


class DispatchPolicy(unittest.TestCase):
    def setUp(self):
        self.team = {"qa": {"max_instances": 2}, "artist": {"max_instances": 1}}
        self.settings = {"max_workers": 3, "max_retries": 1}
        self.job = dict.fromkeys(orca.FIELDS, "revisar")
        self.job.update(role="qa", writes=["Reports/check.md"], deps=[])
        self.task = self.make_task("a", self.job)

    def make_task(self, key, job, status="ready"):
        return {"id": key, "status": status, "spec": orca.PREFIX + json.dumps(job) + "\n\nRol"}

    def test_dependency_must_succeed(self):
        self.job["deps"] = ["b"]
        task = self.make_task("a", self.job)
        with self.assertRaisesRegex(ValueError, "dependencias"):
            orca.eligible(task, {}, [], self.team, self.settings, None)
        self.assertEqual(orca.eligible(task, {"b": {"status": "completed"}}, [], self.team,
                                       self.settings, None), self.job)

    def test_directory_reservation_case_insensitive(self):
        other = self.make_task("b", {**self.job, "writes": ["reports"], "role": "artist"})
        with self.assertRaisesRegex(ValueError, "solapada"):
            orca.eligible(self.task, {"b": other}, [{"taskId": "b", "state": "ready"}],
                          self.team, self.settings, None)
        self.assertFalse(orca.overlaps(["art"], ["artist/mesh"]))

    def test_retry_must_reference_failed_attempt(self):
        self.task.update(status="failed")
        rows = [{"taskId": "a", "dispatchId": "dispatch-b", "state": "failed"}]
        for dispatch, attempts in [(None, rows), ("dispatch-old", rows), ("dispatch-b", rows * 2)]:
            with self.assertRaises(ValueError):
                orca.eligible(self.task, {"a": self.task}, attempts, self.team, self.settings, dispatch)
        self.assertEqual(self.job, orca.eligible(self.task, {"a": self.task}, rows,
                         self.team, self.settings, "dispatch-b"))

    def test_stopped_subscription_attempt_can_retry_with_another_provider(self):
        self.task["status"] = "blocked"
        row = {"taskId": "a", "dispatchId": "previous", "state": "stopped"}
        self.assertEqual(self.job, orca.eligible(self.task, {"a": self.task}, [row],
                                                self.team, self.settings, "previous"))
        row["state"] = "ready"
        with self.assertRaises(ValueError):
            orca.eligible(self.task, {"a": self.task}, [row], self.team, self.settings, "previous")

    def test_run_and_role_limits(self):
        tasks = {str(i): self.make_task(str(i), {**self.job, "writes": []}) for i in range(3)}
        active = [{"taskId": k, "state": "ready"} for k in tasks]
        for count in (2, 3):
            with self.assertRaisesRegex(ValueError, "Límite"):
                orca.eligible(self.task, tasks, active[:count], self.team, self.settings, None)

    def test_scope_and_release(self):
        for path in [".", "/tmp/x", ".git/config", "C:/demo", "a/../b", "src/*", ".studio/state/key"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                orca.contract({**self.job, "writes": [path]}, self.team)
        self.assertTrue(orca.settled({"state": "succeeded", "terminalState": "retained"}))
        self.assertFalse(orca.settled({"state": "lost", "liveness": "unverifiable"}))

    def test_rejects_concurrent_local_mutations(self):
        with tempfile.TemporaryDirectory() as d, orca.exclusive(Path(d)):
            with self.assertRaises(orca.StudioError), orca.exclusive(Path(d)):
                self.fail("El segundo director adquirió el mismo bloqueo")

    def test_offline_schema_and_nonrecursive_hook(self):
        root = Path(__file__).resolve().parents[2]
        if (root / ".studio/managed.json").exists():
            self.skipTest("Installed projects may own a pre-existing orca.yaml.")
        native = json.loads((root / "orca.yaml").read_text())
        self.assertEqual(native["scripts"]["setup"], "python .studio/scripts/studio.py validate")
        self.assertEqual(native["setupAgentStartupPolicy"], "wait-for-setup")
        self.assertEqual(native["defaultTabs"], [{"title": "Studio"}])
