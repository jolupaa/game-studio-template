"""gameplay-replay: input limits everywhere, and real sandbox behaviour where the host supports it."""

import argparse
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".studio/scripts"))

import configuration  # noqa: E402
import gameplay_replay  # noqa: E402


BUDGET = {"max_cases": 3, "max_actions": 5, "wall_seconds": 20, "memory_mib": 256, "output_kib": 64}
SANDBOX_PROBLEM = gameplay_replay.unsupported_reason()
sandboxed = unittest.skipIf(SANDBOX_PROBLEM, f"No sandbox on this host: {SANDBOX_PROBLEM}")


class Project(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / "my project"
        self.root.mkdir()
        self.git("init", "-q")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write(self, relative, text, track=True):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text))
        if track:
            self.git("add", "-f", relative)

    def trace(self, data):
        path = self.base / "trace.json"
        path.write_text(data if isinstance(data, str) else json.dumps(data))
        return path

    def replay(self, source, cases=(["go"],), **budget):
        self.write("game/main.py", source)
        return gameplay_replay.replay(self.root, "game/main.py", self.trace({"cases": list(cases)}),
                                      {**BUDGET, **budget})


class RefusalTest(Project):
    """Refused before anything runs, on every host."""

    def refused(self, game="game/main.py", trace=None, budget=BUDGET):
        trace = {"cases": [["look"]]} if trace is None else trace
        with mock.patch.object(gameplay_replay, "_run_case", side_effect=AssertionError("ran")):
            with self.assertRaises(gameplay_replay.ReplayError) as caught:
                gameplay_replay.replay(self.root, game, self.trace(trace), budget)
        self.assertNotIsInstance(caught.exception, gameplay_replay.UnsupportedHost)
        return str(caught.exception)

    def test_trace_limits(self):
        self.write("game/main.py", "print(1)")
        for trace in ["{", [], {}, {"cases": []}, {"cases": "x"}, {"cases": [[]]}, {"cases": ["look"]},
                      {"cases": [["look"]], "env": {}}, {"cases": [["look"]] * 4},
                      {"cases": [["look"] * 6]}, {"cases": [[1]]}, {"cases": [[""]]},
                      {"cases": [["x" * 201]]}, {"cases": [["a\nb"]]}, {"cases": [["a\x1b[2J"]]},
                      {"cases": [["café"]]}, {"cases": [["get http://example.com"]]},
                      "[" * 100_000, " " * 1_100_000]:
            with self.subTest(trace=str(trace)[:60]):
                self.refused(trace=trace)

    def test_only_a_tracked_project_python_file_can_run(self):
        self.write("game/main.py", "print(1)")
        self.write("game/loose.py", "print(1)", track=False)
        self.write("game/data.txt", "x")
        (self.base / "outside.py").write_text("print(1)")
        (self.root / "link.py").symlink_to(self.base / "outside.py")
        (self.root / "alias").symlink_to(self.root / "game")
        self.git("add", "link.py", "alias")
        for game in ["game/loose.py", "game/data.txt", "../outside.py", str(self.base / "outside.py"),
                     str(self.root / "game/main.py"), "link.py", "alias/main.py", "missing.py", "game", ""]:
            with self.subTest(game=game):
                self.refused(game=game)

    def test_budget_must_be_complete_positive_integers(self):
        self.write("game/main.py", "print(1)")
        for budget in [None, {}, {**BUDGET, "extra": 1}, {**BUDGET, "wall_seconds": 0},
                       {**BUDGET, "memory_mib": 1.5}, {**BUDGET, "max_cases": True}]:
            with self.subTest(budget=budget):
                self.refused(budget=budget)

    def test_an_unsupported_host_never_runs_the_game(self):
        self.write("game/main.py", "print(1)")
        for patch in (mock.patch.object(gameplay_replay.sys, "platform", "win32"),
                      mock.patch.object(gameplay_replay, "_tool", return_value=None),
                      mock.patch.object(gameplay_replay.os, "geteuid", return_value=0, create=True)):
            with self.subTest(patch=patch.attribute), patch, mock.patch.object(gameplay_replay, "_run_case", side_effect=AssertionError("ran")):
                with self.assertRaises(gameplay_replay.UnsupportedHost):
                    gameplay_replay.replay(self.root, "game/main.py", self.trace({"cases": [["a"]]}), BUDGET)


@sandboxed
class ReplayTest(Project):
    def test_emberhold_runs_one_fresh_process_per_case(self):
        source = (ROOT / ".studio/tests/gameplay_benchmark/game.py").read_text()
        result = self.replay(source, cases=[["move s", "move s"], ['{"cmd": "move", "args": ["s"]}']])
        self.assertEqual("completed", result["status"], result)
        positions = [[json.loads(line)["position"] for line in case["stdout"].splitlines()]
                     for case in result["cases"]]
        self.assertEqual([[[2, 3], [2, 4], [2, 5]], [[2, 3], [2, 4]]], positions)
        self.assertEqual(["move s", "move s"], result["cases"][0]["actions"])
        self.assertEqual(64, len(result["game"]["sha256"]))
        self.assertGreater(result["output_bytes"], 0)

    def test_the_game_sees_a_read_only_snapshot_and_disposable_scratch(self):
        self.write("game/rules.py", "NAME = 'sibling'")
        self.write("game/secret.env", "untracked", track=False)
        self.write("private.txt", "outside the game directory")
        home = str(Path.home())
        # An interpreter installed under the home directory is mounted, and nothing beside it.
        python = Path(sys.base_prefix).resolve()
        reachable = [[], [python.relative_to(home).parts[0]]] if python.is_relative_to(home) else [[]]
        probe = f"""
            import json, os, pathlib, rules
            here = pathlib.Path(__file__).parent
            def writes(path):
                try:
                    open(path, "w").close()
                    return True
                except OSError:
                    return False
            seen = os.path.exists("/tmp/marker")
            print(json.dumps({{
                "files": sorted(p.name for p in here.iterdir()), "sibling": rules.NAME,
                "project": writes(here / "new"), "overwrite": writes(__file__),
                "root": writes("/new"), "dev": writes("/dev/new"), "scratch": writes("/tmp/marker"),
                "leftover": seen, "home": os.listdir({home!r}) if os.path.isdir({home!r}) else [],
                "host": os.path.exists({str(self.root)!r}), "env": sorted(os.environ)}}))
        """
        with mock.patch.dict("os.environ", {"STUDIO_SECRET": "token"}):
            result = self.replay(probe, cases=[["a"], ["b"]])
        for case in result["cases"]:
            seen = json.loads(case["stdout"])
            self.assertEqual(["main.py", "rules.py"], seen.pop("files"))
            self.assertNotIn("STUDIO_SECRET", seen.pop("env"))
            self.assertIn(seen.pop("home"), reachable)
            self.assertEqual({"sibling": "sibling", "project": False, "overwrite": False, "root": False,
                              "dev": False, "scratch": True, "leftover": False, "host": False}, seen)
        self.assertFalse((self.root / "game/new").exists())

    def test_there_is_no_network(self):
        result = self.replay("""
            import socket
            try:
                socket.create_connection(("1.1.1.1", 53), 2)
                print("connected")
            except OSError:
                print("blocked")
            print(sorted(name for _, name in socket.if_nameindex()))
        """)
        self.assertEqual("blocked\n['lo']\n", result["cases"][0]["stdout"])

    def test_the_wall_budget_covers_all_cases_together(self):
        started = time.monotonic()
        result = self.replay("import time\ntime.sleep(60)", cases=[["a"], ["b"], ["c"]], wall_seconds=2)
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual("budget_exhausted", result["status"])
        self.assertEqual(["timeout", "not_run", "not_run"], [c["status"] for c in result["cases"]])

    def test_output_is_capped_across_cases(self):
        result = self.replay("import sys\nwhile True: sys.stdout.write('x' * 4096)",
                             cases=[["a"], ["b"]], output_kib=8)
        self.assertEqual("budget_exhausted", result["status"])
        self.assertEqual(["output_limit", "not_run"], [c["status"] for c in result["cases"]])
        self.assertEqual(8192, result["output_bytes"])
        self.assertEqual(8192, len(result["cases"][0]["stdout"]))

    def test_memory_and_cpu_are_bounded(self):
        result = self.replay("bytearray(1024 * 1024 * 1024)", memory_mib=200)
        self.assertEqual(("failed", "error"), (result["status"], result["cases"][0]["status"]))
        self.assertIn("MemoryError", result["cases"][0]["stderr"])
        limits = self.replay("import resource as r\nprint(r.getrlimit(r.RLIMIT_CPU)[1], "
                             "r.getrlimit(r.RLIMIT_AS)[1])", wall_seconds=7, memory_mib=200)
        self.assertEqual(f"7 {200 * 1024 * 1024}\n", limits["cases"][0]["stdout"])

    def test_a_failing_case_does_not_stop_later_cases(self):
        result = self.replay("import sys\nsys.exit(3 if input() == 'bad' else 0)",
                             cases=[["bad"], ["good"]])
        self.assertEqual("failed", result["status"])
        self.assertEqual([("error", 3), ("completed", 0)],
                         [(c["status"], c["exit_code"]) for c in result["cases"]])

    def test_detached_children_die_with_the_case_and_forks_are_limited(self):
        marker = f"studio-replay-{time.time_ns()}"
        source = f"""
            import subprocess, sys
            started = 0
            try:
                for _ in range(200):
                    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "{marker}"],
                                     start_new_session=True)
                    started += 1
            except OSError:
                pass
            print(started, flush=True)
            if input() == "hang":
                import time
                time.sleep(60)
        """
        for action, wall in (("leave", 20), ("hang", 3)):
            result = self.replay(source, cases=[[action]], wall_seconds=wall, memory_mib=128)
            started = int(result["cases"][0]["stdout"])
            self.assertTrue(0 < started < gameplay_replay.MAX_PROCESSES, started)
            alive = []
            for entry in Path("/proc").glob("[0-9]*/cmdline"):
                with contextlib.suppress(OSError):
                    if marker.encode() in entry.read_bytes():
                        alive.append(entry.parent.name)
            self.assertEqual([], alive)


class CommandLineTest(Project):
    def run_cli(self, argv, budget=BUDGET):
        parser = argparse.ArgumentParser()
        gameplay_replay.register(parser.add_subparsers(dest="command"))
        args = parser.parse_args(argv)
        out, err = io.StringIO(), io.StringIO()
        loaded = ({}, {"playtest_budget": budget} if budget else {})
        with mock.patch.object(gameplay_replay, "ROOT", self.root), \
                mock.patch.object(configuration, "load_config", return_value=loaded), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = args.handler(args)
        return code, out.getvalue(), err.getvalue()

    def test_refusals_exit_two_and_unsupported_hosts_exit_three(self):
        self.write("game/main.py", "print(1)")
        argv = ["gameplay-replay", "game/main.py", str(self.trace({"cases": [["a"]]}))]
        code, out, err = self.run_cli(argv, budget=None)
        self.assertEqual((2, ""), (code, out))
        self.assertIn("playtest_budget", err)
        with mock.patch.object(gameplay_replay, "_tool", return_value=None):
            code, out, err = self.run_cli(argv)
        self.assertEqual((3, ""), (code, out))
        self.assertIn("bwrap", err)

    def test_worker_reads_director_budget_only_from_the_same_repository(self):
        self.write("game/main.py", "print(1)")
        self.git("-c", "user.name=Studio", "-c", "user.email=test@example.invalid", "commit", "-qm", "Game")
        director = self.base / "director"
        self.git("worktree", "add", "--detach", str(director))
        argv = ["gameplay-replay", "game/main.py", str(self.trace({"cases": [["a", "b"]]})),
                "--budget-from", str(director)]
        code, _, err = self.run_cli(argv, budget={**BUDGET, "max_actions": 1})
        self.assertEqual(code, 2)
        self.assertIn("actions", err)
        unrelated = self.base / "other"
        subprocess.run(["git", "init", "-q", str(unrelated)], check=True)
        code, _, err = self.run_cli([*argv[:-1], str(unrelated)])
        self.assertEqual(code, 2)
        self.assertIn("different project", err)

    @sandboxed
    def test_evidence_is_json_and_the_exit_code_reports_the_cases(self):
        self.write("game/main.py", "import sys\nsys.exit(input() == 'bad')")
        for action, expected in (("good", 0), ("bad", 1)):
            argv = ["gameplay-replay", "game/main.py", str(self.trace({"cases": [[action]]}))]
            code, out, _ = self.run_cli(argv)
            self.assertEqual(expected, code)
            self.assertEqual(1, len(json.loads(out)["cases"]))


if __name__ == "__main__":
    unittest.main()
