"""Release gate: real Git repositories, Orca records shaped like the live CLI output."""

import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import orchestration as orca
import release_gate as gate

RUN = "run_000000000001"
ARTIFACT = "build/game.bin"
BASE = "studio-project/reviews/0.1.0"
MANIFEST = "studio-project/releases/0.1.0.json"
ROLES = ("qa", "adversarial")


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Studio:
    """A host project plus the native records of one Run."""

    def __init__(self, root):
        self.root = root
        self.tasks, self.shows, self.messages, self.workers = {}, {}, [], []
        self.serial = 0
        self.version, self.base, self.manifest = "0.1.0", BASE, MANIFEST
        self.git("init", "-q", "-b", "main")
        for key, value in (("user.name", "t"), ("user.email", "t@invalid"), ("commit.gpgsign", "false")):
            self.git("config", key, value)
        self.write(".gitignore", "/build/\n")
        self.write("src/game.py", "speed = 1\n")
        self.found = self.commit("Add game")
        self.write("src/game.py", "speed = 2\n")
        self.revision = self.commit("Fix speed")
        self.write(ARTIFACT, "built game 2\n")
        self.digest = sha((root / ARTIFACT).read_bytes())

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

    def candidate(self):
        return {"revision": self.revision, "version": self.version, "artifact": ARTIFACT,
                "artifact_sha256": self.digest}

    def next_candidate(self, version="0.2.0"):
        self.write("src/game.py", f"version = {version!r}\n")
        self.revision = self.commit(f"Candidate {version}")
        self.write(ARTIFACT, f"built game {version}\n")
        self.digest = sha((self.root / ARTIFACT).read_bytes())
        self.version = version
        self.base = f"studio-project/reviews/{version}"
        self.manifest = f"studio-project/releases/{version}.json"

    def finding(self, key="QA-1", role="qa", **changes):
        log = f"{self.base}/{role}/run.log"
        data = {"id": key, "origin": role, "title": "Crash on load", "description": "Loading a save crashes.",
                "severity": "critical", "priority": "blocker", "revision": self.found, "version": "0.0.9",
                "environment": {"os": "Linux"}, "preconditions": ["A save exists"],
                "steps": ["Start the game", "Load the save"], "expected": "The level loads",
                "actual": "The process exits", "frequency": "5/5",
                "evidence": [{"path": log}], "impact": "Progress is lost",
                "regression": {"is_regression": False, "check": "Load a save after every build"},
                "status": "open", "retest": {"status": "not_run"}}
        data.update(changes)
        return data

    def fixed(self, key="QA-1", role="qa", **changes):
        return self.finding(key, role, status="fixed", fix_revision=self.revision,
                            retest={"status": "passed", "check_id": "C-1"}, **changes)

    def review(self, role, key=None, edit=None, log=None, extra=None, body=None, writes=None,
               playtest=None, stamp=True):
        """Create one completed native review: task, dispatch, delivery commit and worker_done."""
        self.serial += 1
        n = self.serial
        key = key or role
        task, dispatch, handle = f"task_{n}", f"ctx_{n}", f"structworker_{n}"
        folder = f"{self.base}/{key}"
        writes = writes or [folder]
        log_path, report_path = f"{folder}/run.log", f"{folder}/report.json"
        log = log if log is not None else f"{self.digest}  {ARTIFACT}\n{role} attempt {n}: ok\n"
        report = {"schema": "studio-review/1", "role": role, "task": task, "dispatch": dispatch,
                  "candidate": {k: v for k, v in self.candidate().items() if k != "artifact"},
                  "environment": {"os": "Linux", "hardware": "x86_64"}, "verdict": "pass",
                  "checks": [{"id": "C-1", "kind": "executed", "description": "Smoke test the package",
                              "command": f"./{ARTIFACT} --smoke", "exit_code": 0, "expected": "Exit 0",
                              "actual": "Exit 0", "result": "pass", "finding_ids": [],
                              "evidence": [{"path": log_path}]}],
                  "findings": [], "hypotheses": [], "untested": [], "risks": []}
        if edit:
            edit(report)
        self.write(log_path, log)
        if stamp:
            for entry in report["checks"] + report["findings"]:
                for ref in entry["evidence"]:
                    if "sha256" not in ref and (self.root / ref["path"]).is_file():
                        ref["sha256"] = sha((self.root / ref["path"]).read_bytes())
        self.write(report_path, json.dumps(report, indent=2))
        for path, content in (extra or {}).items():
            self.write(path, content)
        commit = self.commit(f"Review {key}")
        job = dict.fromkeys(orca.FIELDS, "review")
        job.update(role=role, writes=writes, deps=[])
        if role == "adversarial":
            job["playtest"] = playtest or {
                "candidate": self.revision, "artifact": ARTIFACT, "artifact_sha256": self.digest,
                "trigger": "release", "phase": "discovery"}
        message = f"msg_{n}"
        self.tasks[task] = {
            "id": task, "run_id": RUN, "status": "completed", "task_title": f"Review {key}",
            "spec": orca.PREFIX + json.dumps(job) + "\n\nRole guide",
            "result": json.dumps({"provenance": "worker_report", "outcome": "succeeded", "messageId": message,
                                  "reportedBy": handle, "completedBy": handle})}
        self.shows[dispatch] = {
            "dispatch": {"id": dispatch, "runId": RUN, "taskId": task, "status": "completed",
                         "assigneeHandle": handle, "processIncarnation": f"structured:{n}"},
            "worker": {"dispatchId": dispatch, "state": "succeeded", "worktreeId": f"repo::/w/{n}"},
            "projection": {"outcome": "succeeded"}}
        self.workers.insert(0, {"dispatchId": dispatch, "taskId": task, "runId": RUN,
                                "workerState": "succeeded", "dispatchStatus": "completed"})
        self.messages.append({
            "id": message, "run_id": RUN, "from_handle": handle, "type": "worker_done",
            "subject": "Review done", "body": body if body is not None else f"Delivered commit {commit}.",
            "payload": json.dumps({"taskId": task, "dispatchId": dispatch, "outcome": "succeeded",
                                   "filesModified": [report_path, log_path],
                                   "reportPath": f"/w/{n}/{report_path}"})})
        return {"task": task, "dispatch": dispatch, "commit": commit, "report": report_path}

    def release(self, reviews=None, **changes):
        reviews = reviews or {role: self.review(role) for role in ROLES}
        data = {"schema": "studio-release/1", "run": RUN, "candidate": self.candidate(), "reviews": reviews}
        data.update(changes)
        self.write(self.manifest, json.dumps(data, indent=2))
        self.commit("Record release manifest")
        return reviews

    def call(self, root, *args, **_):
        options = dict(zip(args[2::1], args[3::1]))
        command = args[1]
        if command == "task-list":
            return {"runId": options["--run"], "tasks": list(self.tasks.values())}
        if command == "worker-list":
            start = int(options.get("--cursor", 0))
            more = start + 1 < len(self.workers)
            return {"workers": self.workers[start:start + 1],
                    "page": {"nextCursor": str(start + 1) if more else None, "hasMore": more}}
        if command == "worker-show":
            return self.shows[options["--dispatch"]]
        if command == "inbox":
            return {"messages": self.messages}
        raise AssertionError(f"The gate must only read Orca, got {args}")

    def evaluate(self, **kwargs):
        return gate.evaluate(self.root, self.manifest, call=self.call, **kwargs)


class GateCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.s = Studio(Path(folder.name).resolve())

    def assertBlocked(self, pattern, **kwargs):
        result = self.s.evaluate(**kwargs)
        self.assertFalse(result["passed"], "The release passed")
        self.assertRegex("\n".join(result["failures"]), pattern)
        return result

    def assertPasses(self):
        result = self.s.evaluate()
        self.assertEqual([], result["failures"])
        self.assertTrue(result["passed"])
        return result

    def one(self, role="qa", **kwargs):
        """Release where one role's review is customised and the other is clean."""
        reviews = {role: self.s.review(role, **kwargs)}
        other = next(r for r in ROLES if r != role)
        reviews[other] = self.s.review(other)
        self.s.release(reviews)
        return reviews


class Provenance(GateCase):
    def test_two_independent_reviews_pass(self):
        self.s.release()
        result = self.assertPasses()
        self.assertEqual(RUN, result["run"])
        self.assertEqual(self.s.revision, result["candidate"]["revision"])

    def test_both_roles_required_and_reported_separately(self):
        self.s.release({"qa": self.s.review("qa")})
        self.assertBlocked("adversarial")

    def test_each_role_is_evaluated(self):
        self.s.release()
        for task in self.s.tasks.values():
            task["status"] = "failed"
        result = self.assertBlocked("qa: ")
        self.assertRegex("\n".join(result["failures"]), "adversarial: ")

    def test_one_dispatch_cannot_serve_both_roles(self):
        qa = self.s.review("qa")
        self.s.release({"qa": qa, "adversarial": qa})
        self.assertBlocked("separate")

    def test_other_run(self):
        self.s.release()
        self.assertBlocked("Run", run="run_ffffffffffff")

    def test_native_state_is_required(self):
        changes = {
            "task": lambda: self.s.tasks["task_1"].update(status="dispatched"),
            "manual": lambda: self.s.tasks["task_1"].update(result=json.dumps({"outcome": "succeeded"})),
            "dispatch": lambda: self.s.shows["ctx_1"]["dispatch"].update(status="failed"),
            "worker": lambda: self.s.shows["ctx_1"]["worker"].update(state="failed"),
            "outcome": lambda: self.s.shows["ctx_1"]["projection"].update(outcome="in_progress"),
            "foreign": lambda: self.s.shows["ctx_1"]["dispatch"].update(runId="run_other"),
            "message": lambda: self.s.messages.pop(0),
            "sender": lambda: self.s.messages[0].update(from_handle="someone"),
        }
        self.s.release()
        saved = json.dumps([self.s.tasks, self.s.shows, self.s.messages])
        for name, change in changes.items():
            with self.subTest(name):
                self.s.tasks, self.s.shows, self.s.messages = json.loads(saved)
                change()
                self.assertBlocked("qa: ")

    def test_task_role_must_match(self):
        qa, adv = self.s.review("qa"), self.s.review("adversarial")
        self.s.release({"qa": adv, "adversarial": qa})
        self.assertBlocked("role")

    def test_superseded_attempt(self):
        self.s.release()
        self.s.workers.insert(0, {"dispatchId": "ctx_9", "taskId": "task_1", "dispatchStatus": "failed"})
        self.assertBlocked("latest")

    def test_worker_report_must_name_delivery_commit(self):
        self.one(body="All checks pass.")
        self.assertBlocked("commit SHA")

    def test_delivery_stays_in_write_scope(self):
        self.one(extra={"src/game.py": "speed = 99\n"})
        self.assertBlocked("write scope")

    def test_report_edited_after_delivery(self):
        reviews = self.one()
        report = self.s.root / reviews["qa"]["report"]
        report.write_text(report.read_text() + "\n")
        self.s.commit("Touch up report")
        self.assertBlocked("changed after delivery")

    def test_artifact_must_match(self):
        self.s.release()
        self.s.write(ARTIFACT, "another build\n")
        self.assertBlocked("artifact")

    def test_report_for_another_build(self):
        self.one(edit=lambda r: r["candidate"].update(artifact_sha256="0" * 64))
        self.assertBlocked("candidate")

    def test_source_changed_after_candidate(self):
        self.s.release()
        self.s.write("src/game.py", "speed = 3\n")
        self.s.commit("Late change")
        self.assertBlocked("after the candidate")

    def test_adversarial_playtest_binding(self):
        self.one("adversarial", playtest={"candidate": self.s.found, "artifact": ARTIFACT,
                                          "artifact_sha256": self.s.digest, "trigger": "release",
                                          "phase": "discovery"})
        self.assertBlocked("playtest")

    def test_review_still_running(self):
        extra = self.s.review("qa", key="qa-late")
        self.s.tasks[extra["task"]].update(status="dispatched", result=None)
        self.s.release()
        self.assertBlocked("still running")


class Evidence(GateCase):
    def test_static_checks_are_not_execution(self):
        self.one(edit=lambda r: r["checks"][0].update(kind="static"))
        self.assertBlocked("executed")

    def test_not_run_is_not_execution(self):
        self.one(edit=lambda r: r["checks"][0].update(result="not_run"))
        self.assertBlocked("executed")

    def test_executed_log_names_the_artifact(self):
        self.one(log="status: ok\n")
        self.assertBlocked("artifact SHA-256")

    def test_executed_check_needs_command_or_steps(self):
        self.one(edit=lambda r: r["checks"][0].pop("command"))
        self.assertBlocked("command")

    def test_bad_references(self):
        cases = {"https://example.invalid/log": "repository path", "/etc/hostname": "repository path",
                 "studio-project/../src/game.py": "repository path", "src/game.py": "repository path",
                 f"{BASE}/qa/absent.log": "not committed"}
        for path, message in cases.items():
            with self.subTest(path):
                self.setUp()
                self.one(edit=lambda r: r["checks"][0].update(
                    evidence=[{"path": path, "sha256": "0" * 64}]))
                self.assertBlocked(message)

    def test_hash_mismatch(self):
        self.one(edit=lambda r: r["checks"][0]["evidence"][0].update(sha256="0" * 64))
        self.assertBlocked("SHA-256 differs")

    @unittest.skipIf(os.name == "nt", "Needs symbolic links")
    def test_symlinked_evidence(self):
        link = self.s.root / BASE / "qa/link.log"
        link.parent.mkdir(parents=True)
        os.symlink("run.log", link)
        self.one(edit=lambda r: r["checks"][0]["evidence"].append(
            {"path": f"{BASE}/qa/link.log", "sha256": sha(b"run.log")}))
        self.assertBlocked("regular file")

    def test_large_file_pointer_is_external(self):
        pointer = "version https://git-lfs.github.com/spec/v1\n"
        path = f"{BASE}/qa/video.bin"
        self.one(extra={path: pointer}, edit=lambda r: r["checks"][0]["evidence"].append(
            {"path": path, "sha256": sha(pointer.encode())}))
        self.assertBlocked("LFS")

    def test_evidence_produced_before_delivery_is_stale(self):
        path = f"{BASE}/qa/old.log"
        text = f"{self.s.digest}\nold\n"
        self.s.write(path, text)
        self.s.commit("Old log")
        self.one(edit=lambda r: r["checks"][0].update(evidence=[{"path": path, "sha256": sha(text.encode())}]))
        self.assertBlocked("delivery commit")

    def test_reviews_cannot_share_evidence(self):
        log = f"{self.s.digest}\nsame output\n"
        self.s.release({role: self.s.review(role, log=log) for role in ROLES})
        self.assertBlocked("same executed evidence")


class Findings(GateCase):
    def add(self, *findings, check=None, verdict=None, **kwargs):
        def edit(report):
            report["findings"] = list(findings)
            report["checks"][0].update(check or {})
            if verdict:
                report["verdict"] = verdict
        self.one(edit=edit, **kwargs)

    def test_open_blockers(self):
        for changes in ({"severity": "critical", "priority": "low"}, {"severity": "low", "priority": "blocker"}):
            with self.subTest(**changes):
                self.setUp()
                self.add(self.s.finding(**changes))
                self.assertBlocked("QA-1 is an open blocker")

    def test_open_minor_defect_is_reported_not_blocking(self):
        def edit(report):
            report["findings"] = [self.s.finding(severity="low", priority="low")]
            report["checks"].append({**report["checks"][0], "id": "C-2", "result": "fail",
                                     "exit_code": 1, "finding_ids": ["QA-1"]})
        self.one(edit=edit)
        self.assertEqual("QA-1", self.assertPasses()["open_findings"][0]["id"])

    def test_failed_check_needs_a_finding(self):
        def edit(report):
            report["checks"].append({**report["checks"][0], "id": "C-2", "result": "fail"})
        self.one(edit=edit)
        self.assertBlocked("C-2 failed without")

    def test_fix_with_passing_retest(self):
        self.add(self.s.fixed(), check={"finding_ids": ["QA-1"]})
        self.assertPasses()

    def test_fix_without_independent_retest(self):
        cases = {"not_run": {"status": "not_run"}, "failed": {"status": "failed", "check_id": "C-1"},
                 "missing check": {"status": "passed", "check_id": "C-9"},
                 "claim only": {"status": "passed"}}
        for name, retest in cases.items():
            with self.subTest(name):
                self.setUp()
                finding = self.s.fixed()
                finding["retest"] = retest
                self.add(finding, check={"finding_ids": ["QA-1"]})
                self.assertBlocked("QA-1")

    def test_retest_check_must_cover_the_finding(self):
        self.add(self.s.fixed())
        self.assertBlocked("retest")

    def test_fix_revision_must_be_between_found_and_candidate(self):
        for value in (None, "found", "0" * 40):
            with self.subTest(value=value):
                self.setUp()
                finding = self.s.fixed()
                finding["fix_revision"] = self.s.found if value == "found" else value
                self.add(finding, check={"finding_ids": ["QA-1"]})
                self.assertBlocked("fix_revision")

    def test_required_fields(self):
        for field in ("title", "severity", "revision", "environment", "steps", "expected", "actual",
                      "frequency", "evidence", "impact", "regression", "retest", "priority", "version",
                      "preconditions", "description"):
            with self.subTest(field):
                report = {"findings": [self.s.finding(evidence=[{"path": "a", "sha256": "0" * 64}])]}
                del report["findings"][0][field]
                self.assertRegex("\n".join(gate.validate_report(report)), f"QA-1.*{field}")

    def test_ids_are_unique_and_namespaced(self):
        minor = {"severity": "low", "priority": "low"}
        self.add(self.s.finding(**minor), self.s.finding(**minor))
        self.assertBlocked("duplicate")
        self.setUp()
        self.add(self.s.finding("ADV-1", **minor))
        self.assertBlocked("prefix")

    def test_failing_verdict(self):
        self.add(verdict="fail")
        self.assertBlocked("verdict")

    def test_failing_review_still_names_its_blockers(self):
        self.add(self.s.finding(), verdict="fail")
        self.assertBlocked("QA-1 is an open blocker")

    def test_hypotheses_do_not_block_and_gaps_are_explicit(self):
        def edit(report):
            report["hypotheses"] = [{"id": "H-1", "description": "Saves may race", "how_to_test": "Stress"}]
            report["untested"] = [{"area": "Gamepad", "reason": "No device", "risk": "Input may fail"}]
            report["risks"] = [{"description": "Single platform", "severity": "medium"}]
        self.one(edit=edit)
        result = self.assertPasses()
        self.assertEqual("Gamepad", result["untested"][0]["area"])
        self.assertEqual(1, len(result["hypotheses"]))
        self.assertEqual(1, len(result["risks"]))
        self.setUp()
        self.one(edit=lambda r: r.pop("untested"))
        self.assertBlocked("untested")

    def test_malformed_report_fails_closed(self):
        for edit in (lambda r: r.update(checks="all passed"), lambda r: r.update(findings=[None]),
                     lambda r: r.update(candidate=None), lambda r: r["checks"][0].update(evidence="log")):
            self.setUp()
            self.one(edit=edit, stamp=False)
            self.assertBlocked("qa: ")


class Cycles(GateCase):
    def earlier(self, role="qa", **changes):
        """A previous cycle that found a blocker against an older revision."""
        def edit(report):
            report.update(verdict="fail")
            report["candidate"]["revision"] = self.s.found
            report["findings"] = [self.s.finding(**changes)]
        return self.s.review(role, key="cycle1", edit=edit)


class History(Cycles):
    def test_blocker_cannot_be_dropped(self):
        self.earlier()
        self.s.release()
        self.assertBlocked("QA-1.*earlier")

    def test_deleting_or_downgrading_the_report_does_not_clear_it(self):
        old = self.earlier()
        (self.s.root / old["report"]).unlink()
        self.s.commit("Remove old report")
        self.s.tasks.clear()
        self.s.release()
        self.assertBlocked("QA-1.*earlier")

    def test_downgraded_blocker_still_needs_retest(self):
        self.earlier()
        self.one(edit=lambda r: r.update(findings=[self.s.finding(severity="low", priority="low")]))
        self.assertBlocked("QA-1")

    def on_side_branch(self, action):
        self.s.git("checkout", "-q", "-b", "side")
        action()
        self.s.git("checkout", "-q", "main")

    def test_unrelated_branch_is_ignored(self):
        self.on_side_branch(self.earlier)
        self.s.tasks.clear()
        self.s.release()
        self.assertPasses()

    def test_same_run_receipt_counts_even_if_not_integrated(self):
        self.on_side_branch(self.earlier)
        self.s.release()
        self.assertBlocked("QA-1.*earlier")

    def test_integrated_report_of_an_unrelated_candidate_is_ignored(self):
        self.s.git("checkout", "-q", "-b", "side", self.s.found)
        self.s.write("src/other.py", "x = 1\n")
        other = self.s.commit("Another product line")
        self.s.git("checkout", "-q", "main")

        def edit(report):
            report.update(verdict="fail", findings=[self.s.finding()])
            report["candidate"]["revision"] = other
        self.s.review("qa", key="other-line", edit=edit)
        self.s.tasks.clear()
        self.s.release()
        self.assertPasses()

    def test_independent_retest_clears_it(self):
        self.earlier()

        def edit(report):
            report["findings"] = [self.s.fixed()]
            report["checks"][0]["finding_ids"] = ["QA-1"]
        self.one("adversarial", edit=lambda r: (edit(r), r["findings"][0].update(
            evidence=[{"path": f"{BASE}/adversarial/run.log"}])))
        self.assertPasses()

    def test_found_revision_is_permanent(self):
        self.earlier()

        def edit(report):
            report["findings"] = [self.s.fixed(revision=self.s.git("rev-parse", f"{self.s.found}"))]
            report["findings"][0]["revision"] = "1" * 40
            report["checks"][0]["finding_ids"] = ["QA-1"]
        self.one(edit=edit)
        self.assertBlocked("QA-1")

    def test_unreadable_prior_review(self):
        old = self.s.review("qa", key="lost", body="done")
        self.assertTrue(old)
        self.s.release()
        self.assertBlocked("prior review")


class CarriedClosure(Cycles):
    """A verified earlier release closes blockers for its descendants."""

    def close_in_first_release(self, **release):
        self.earlier()

        def edit(report):
            report["findings"] = [self.s.fixed()]
            report["checks"][0]["finding_ids"] = ["QA-1"]
        reviews = {"qa": self.s.review("qa", edit=edit), "adversarial": self.s.review("adversarial")}
        self.s.release(reviews, **release)
        return reviews

    def release_next(self):
        self.s.next_candidate()
        self.s.release()

    def test_closure_carries_forward(self):
        self.close_in_first_release()
        self.assertPasses()
        self.release_next()
        self.assertEqual(["QA-1"], self.assertPasses()["closed_by_earlier_releases"])

    def test_unverifiable_record_closes_nothing(self):
        reviews = self.close_in_first_release()
        self.release_next()
        self.s.shows[reviews["adversarial"]["dispatch"]]["projection"]["outcome"] = "failed"
        result = self.assertBlocked("QA-1.*earlier")
        self.assertRegex(" ".join(result["unverified_records"]), "0.1.0.json")

    def test_handwritten_record_closes_nothing(self):
        self.earlier()

        def claim(report):
            report["findings"] = [self.s.fixed()]
        fake = {"task": "task_99", "dispatch": "ctx_99", "commit": self.s.revision,
                "report": f"{BASE}/claim/report.json"}
        self.s.write(fake["report"], json.dumps({"schema": "studio-review/1", "verdict": "pass",
                                                 "candidate": self.s.candidate(),
                                                 "findings": [self.s.fixed()]}))
        self.s.commit("Claim a fix")
        self.s.release({"qa": fake, "adversarial": fake})
        self.s.next_candidate()
        self.s.release()
        self.assertBlocked("QA-1.*earlier")

    def test_failing_record_closes_nothing(self):
        self.earlier()

        def edit(report):
            report.update(verdict="fail", findings=[self.s.fixed()])
            report["checks"][0]["finding_ids"] = ["QA-1"]
        self.s.release({"qa": self.s.review("qa", edit=edit), "adversarial": self.s.review("adversarial")})
        self.release_next()
        self.assertBlocked("QA-1.*earlier")

    def test_blocker_recorded_after_closure_reopens(self):
        self.close_in_first_release()
        self.s.review("adversarial", key="post-release",
                      edit=lambda r: r.update(verdict="fail", findings=[self.s.finding()]))
        self.release_next()
        self.assertBlocked("QA-1.*earlier")


class SameCandidate(GateCase):
    def first_try(self, **changes):
        finding = self.s.finding(revision=self.s.revision, **changes)
        self.s.review("qa", key="first-try", edit=lambda r: r.update(verdict="fail", findings=[finding]))

    def retest(self, **changes):
        def edit(report):
            finding = self.s.finding(revision=self.s.revision,
                                     retest={"status": "passed", "check_id": "C-1"}, **changes)
            report["findings"] = [finding]
            report["checks"][0]["finding_ids"] = ["QA-1"]
        self.one(edit=edit)

    def test_earlier_findings_must_be_addressed(self):
        self.first_try(severity="high", priority="high")
        self.s.release()
        self.assertBlocked("QA-1.*same candidate")

    def test_resolution_without_production_change(self):
        self.first_try()
        self.retest(status="resolved", resolution="The test save was truncated by a full disk")
        result = self.assertPasses()
        self.assertEqual("QA-1", result["resolved_without_change"][0]["id"])

    def test_resolution_needs_explanation_and_retest(self):
        self.first_try()
        self.retest(status="resolved")
        self.assertBlocked("resolution")

    def test_open_blocker_stays_blocking(self):
        self.first_try()
        self.one(edit=lambda r: r.update(findings=[self.s.finding(revision=self.s.revision)]))
        self.assertBlocked("QA-1 is an open blocker")


class WorkingTree(GateCase):
    def test_uncommitted_production_changes(self):
        changes = {"modified": lambda: self.s.write("src/game.py", "speed = 9\n"),
                   "untracked": lambda: self.s.write("src/new.py", "x = 1\n"),
                   "deleted": lambda: (self.s.root / "src/game.py").unlink(),
                   "staged": lambda: (self.s.write("src/game.py", "speed = 8\n"), self.s.git("add", "src"))}
        for name, change in changes.items():
            with self.subTest(name):
                self.setUp()
                self.s.release()
                change()
                self.assertBlocked("uncommitted")

    def test_local_overrides_and_project_notes_are_ignored(self):
        self.s.release()
        self.s.write(".studio/local/team.yaml", "{}\n")
        self.s.write(".studio/state/session.json", "{}\n")
        self.s.write(".studio/scripts/__pycache__/studio.cpython.pyc", "cache")
        self.s.write("studio-project/status.md", "draft\n")
        self.assertPasses()

    def test_untracked_artifact_is_not_a_source_change(self):
        self.s.write(".gitignore", "")
        self.s.git("add", ".gitignore")
        self.s.git("commit", "-q", "-m", "Stop ignoring builds")
        self.s.revision = self.s.git("rev-parse", "HEAD")
        self.s.commit = lambda message: (self.s.git("add", "studio-project"),
                                         self.s.git("commit", "-q", "-m", message),
                                         self.s.git("rev-parse", "HEAD"))[-1]
        self.s.release()
        self.assertPasses()


class Hosts(GateCase):
    def test_missing_process_incarnation(self):
        self.s.release()
        for show in self.s.shows.values():
            del show["dispatch"]["processIncarnation"]
        self.assertPasses()

    def test_same_worker_handle(self):
        reviews = {role: self.s.review(role) for role in ROLES}
        handle = self.s.shows[reviews["qa"]["dispatch"]]["dispatch"]["assigneeHandle"]
        self.s.shows[reviews["adversarial"]["dispatch"]]["dispatch"].update(
            assigneeHandle=handle, processIncarnation=None)
        self.s.messages[1]["from_handle"] = handle
        task = self.s.tasks[reviews["adversarial"]["task"]]
        task["result"] = json.dumps({**json.loads(task["result"]), "reportedBy": handle})
        self.s.release(reviews)
        self.assertBlocked("separate")


class Interface(GateCase):
    def parse(self, *argv):
        parser = argparse.ArgumentParser()
        gate.register(parser.add_subparsers(dest="command"))
        return parser.parse_args(argv)

    def test_cli_exit_codes_and_json(self):
        self.s.release()
        args = self.parse("release-check", MANIFEST)
        for expected in (0, 1):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = args.handler(args, root=self.s.root, call=self.s.call)
            self.assertEqual(expected, code)
            self.assertEqual(not expected, json.loads(out.getvalue())["passed"])
            self.s.write(ARTIFACT, "tampered\n")

    def test_require_raises(self):
        self.s.release()
        self.assertTrue(gate.require(self.s.root, MANIFEST, run=RUN, call=self.s.call)["passed"])
        with self.assertRaisesRegex(gate.ReleaseError, "Run"):
            gate.require(self.s.root, MANIFEST, run="run_other", call=self.s.call)

    def test_manifest_must_be_committed(self):
        self.s.release()
        self.s.write(MANIFEST, "{}")
        self.assertBlocked("manifest")

    def test_orca_failure_fails_closed(self):
        self.s.release()

        def broken(*_, **__):
            raise orca.StudioError("runtime unreachable")
        result = gate.evaluate(self.s.root, MANIFEST, call=broken)
        self.assertFalse(result["passed"])
        self.assertIn("unreachable", result["failures"][0])

    def test_published_examples_follow_the_schema(self):
        root = Path(__file__).resolve().parents[2]
        for name in (".studio/templates/adversarial-findings.md", "docs/RELEASE_GATE.md"):
            path = root / name
            if not path.is_file():
                self.skipTest("Installed projects may omit repository documentation.")
            blocks = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", path.read_text(), re.S)]
            reports = [b for b in blocks if b.get("schema") == "studio-review/1"]
            self.assertTrue(reports, name)
            for report in reports:
                self.assertEqual([], gate.validate_report(report), name)


if __name__ == "__main__":
    unittest.main()
