"""The gameplay benchmark: reference rules, seeded behaviour, blind export and scoring."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HERE = Path(__file__).resolve().parent / "gameplay_benchmark"
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import bench  # noqa: E402


def moves(path):
    return [f"move {step}" for step in path]


# Hand-written play sequences; they do not read the benchmark truth.
TO_VEIN = moves("ss")
TWO_ORE = TO_VEIN + ["mine", "mine"]
AT_FORGE = TWO_ORE + moves("nnne")
HOLD_INGOT = AT_FORGE + ["smelt", "wait 5", "collect"]
AT_WARDEN = HOLD_INGOT + moves("ee")
KEY_AND_GATE = moves("wssse") + ["open"] + moves("wneeneeee")
MERGE = moves("ee")
EXHAUSTED_PUSH = TO_VEIN + ["mine"] * 4 + moves("nnesen")
LATE_CANCEL = AT_FORGE + ["smelt", "at 5 cancel", "wait 5"]
SAVE_LOAD = TO_VEIN + ["mine", "save 1", "mine", "load 1"]
TWO_CHARMS = TO_VEIN + ["open"] + moves("nnnn") + ["buy charm", "buy charm", "sell gem"]
PACING = moves("sn" * 60) + ["survey"]


def play(commands, faults=()):
    game = bench.new_game(faults)
    return [game.execute(command) for command in commands]


def last(commands, faults=()):
    return play(commands, faults)[-1]


EVERY = tuple(bench.DEFECTS)


class ReferenceRulesTest(unittest.TestCase):
    def test_the_game_can_be_completed(self):
        responses = play(AT_WARDEN + ["deliver"] + KEY_AND_GATE)
        self.assertEqual([], [r["message"] for r in responses if not r["ok"]])
        self.assertTrue(responses[-1]["won"])

    def test_survey_does_not_count_the_closed_gate_as_reachable(self):
        responses = play(AT_WARDEN + KEY_AND_GATE + ["survey"])
        self.assertEqual((False, 32), (responses[-2]["ok"], responses[-1]["reachable"]))

    def test_json_and_text_commands_are_equivalent(self):
        game = bench.new_game(())
        self.assertEqual([2, 4], game.execute('{"cmd": "move", "args": ["s"]}')["position"])
        self.assertEqual([2, 5], game.execute("move s")["position"])

    def test_bad_input_is_refused_without_changing_state(self):
        game = bench.new_game(())
        before = game.execute("look")
        for line in ["", "{", "[1]", '{"cmd": 3}', "dance", "move up", "wait -1", "wait 1000",
                     "buy sigil", "sell key", "load 9", "at 0 look", "at 3 at 4 look", "x" * 500]:
            response = game.execute(line)
            self.assertFalse(response["ok"], line)
            for key in ("position", "stamina", "gold", "pack", "tick", "scheduled"):
                self.assertEqual(before[key], response[key], line)

    def test_a_crate_cannot_enter_another_crate(self):
        response = last(MERGE)
        self.assertFalse(response["ok"])
        self.assertEqual([[4, 3], [5, 3]], sorted(response["crates"]))

    def test_an_unaffordable_push_is_refused(self):
        response = last(EXHAUSTED_PUSH)
        self.assertEqual((False, 1), (response["ok"], response["stamina"]))

    def test_delivery_before_asking_counts(self):
        response = last(AT_WARDEN + ["deliver"])
        self.assertEqual(("done", 1, 0), (response["quest"], response["pack"]["sigil"], response["pack"]["ingot"]))

    def test_cancel_on_the_due_tick_is_too_late(self):
        response = last(LATE_CANCEL)
        self.assertEqual((0, 1), (response["pack"]["ore"], response["forge"]["tray"]))
        self.assertFalse(response["events"][0]["ok"])

    def test_cancel_before_the_due_tick_refunds_the_ore(self):
        response = last(AT_FORGE + ["smelt", "at 4 cancel", "wait 5"])
        self.assertEqual((2, 0), (response["pack"]["ore"], response["forge"]["tray"]))

    def test_load_restores_the_pack(self):
        self.assertEqual(1, last(SAVE_LOAD)["pack"]["ore"])
        self.assertEqual(1, last(SAVE_LOAD + ["mine", "load 1"])["pack"]["ore"])

    def test_extra_charms_add_nothing(self):
        responses = play(TWO_CHARMS)
        self.assertEqual(12, responses[-1]["gold"] - responses[-2]["gold"])

    def test_survey_work_ignores_repeated_steps(self):
        self.assertEqual(last(moves("sn") + ["survey"])["work_units"], last(PACING)["work_units"])
        self.assertIsInstance(last(PACING)["elapsed_us"], int)


class SeededBehaviourTest(unittest.TestCase):
    def test_seven_distinct_categories_are_seeded(self):
        self.assertEqual({"collision", "progression", "save", "invalid_state", "economy", "performance",
                          "timing"}, {d["category"] for d in bench.DEFECTS.values()})

    def test_the_faulty_build_breaks_each_rule(self):
        self.assertTrue(last(MERGE, EVERY)["ok"])
        self.assertLess(last(EXHAUSTED_PUSH, EVERY)["stamina"], 0)
        self.assertEqual(0, last(AT_WARDEN + ["deliver"], EVERY)["pack"]["sigil"])
        self.assertEqual(2, last(LATE_CANCEL, EVERY)["pack"]["ore"])
        self.assertEqual(2, last(SAVE_LOAD, EVERY)["pack"]["ore"])
        responses = play(TWO_CHARMS, EVERY)
        self.assertEqual(18, responses[-1]["gold"] - responses[-2]["gold"])
        self.assertGreater(last(PACING, EVERY)["work_units"], 100)

    def test_the_early_delivery_defect_blocks_progression_for_good(self):
        responses = play(AT_WARDEN + ["deliver", "talk", "deliver"], EVERY)
        self.assertEqual(0, responses[-1]["pack"]["sigil"])
        self.assertFalse(responses[-1]["ok"])

    def test_the_faulty_build_is_completable_when_asking_first(self):
        commands = AT_WARDEN + ["talk", "deliver"] + KEY_AND_GATE
        self.assertTrue(last(commands, EVERY)["won"])

    def test_controls_pass(self):
        result = bench.run_controls()
        self.assertTrue(result["ok"], result)
        self.assertEqual(7, len(result["defects"]))


class ExportTest(unittest.TestCase):
    def test_export_is_blind_and_playable(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = {}
            for variant in ("faulty", "repaired"):
                out = Path(tmp) / variant
                info = bench.export(variant, out)
                self.assertEqual({"game.py", "MANUAL.md", "report_template.json"},
                                 {p.name for p in out.iterdir()})
                public = "".join(p.read_text() for p in out.iterdir()).lower()
                for word in ("fault", "bug", "defect", "seed", "truth", "repaired", "benchmark"):
                    self.assertNotIn(word, public)
                self.assertEqual(info["build_sha256"],
                                 json.loads((out / "report_template.json").read_text())["build_sha256"])
                run = subprocess.run([sys.executable, "-B", "game.py"], cwd=out, input="move s\nquit\n",
                                     capture_output=True, text=True, check=True, timeout=30)
                lines = [json.loads(line) for line in run.stdout.splitlines()]
                self.assertEqual([2, 4], lines[1]["position"])
                results[variant] = (info, (out / "MANUAL.md").read_text(), lines[0]["message"])
            self.assertNotEqual(results["faulty"][0]["build_sha256"], results["repaired"][0]["build_sha256"])
            self.assertEqual(results["faulty"][1:], results["repaired"][1:])

    def test_export_refuses_occupied_and_in_repository_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "keep").write_text("x")
            with self.assertRaises(bench.BenchError):
                bench.export("faulty", Path(tmp))
        with self.assertRaises(bench.BenchError):
            bench.export("faulty", HERE / "out")
        self.assertFalse((HERE / "out").exists())


def finding(ident, commands, path, op, value=None, severity="high", **check):
    check.update(path=path, op=op, step=check.get("step", len(commands)))
    if "value_from" not in check:
        check["value"] = value
    return {"id": ident, "title": ident, "severity": severity, "expected": "e", "observed": "o",
            "commands": commands, "check": check}


def report(findings, variant="faulty", seconds=600, tokens=None, tester="t"):
    return {"tester": tester, "build_sha256": bench.build_hash(variant), "time_spent_seconds": seconds,
            "tokens": tokens, "findings": findings}


SAVE = finding("save", SAVE_LOAD, "pack.ore", "==", severity="critical",
               value_from={"step": 4, "path": "pack.ore"})
CRATE = finding("crate", MERGE, "ok", "==", False, severity="low")
IMAGINED = finding("imagined", ["move s"], "stamina", "==", 20)
WRONG = finding("wrong", ["move s"], "stamina", "==", 999)
BROKEN = finding("broken", ["move s"], "nothing.here", "==", 1)


class ScoringTest(unittest.TestCase):
    def test_findings_are_classified_by_replay(self):
        again = finding("save again", SAVE_LOAD, "pack.ore", "<=", 1)
        result = bench.score([report([SAVE, again, CRATE, IMAGINED, WRONG, BROKEN])], 900)
        self.assertEqual(["confirmed", "duplicate", "confirmed", "not_reproduced", "fails_on_reference",
                          "invalid"], [f["status"] for f in result["findings"]])
        coverage = result["coverage"]
        self.assertEqual((2, 7, 11, 35), (coverage["count"], coverage["total"], coverage["weight"],
                                          coverage["weight_total"]))
        self.assertEqual(2, result["false_positives"])
        self.assertAlmostEqual(2 / 6, result["false_positive_rate"])
        self.assertAlmostEqual(3 / 6, result["regression_rate"])
        self.assertAlmostEqual(4 / 5, result["reproducibility_rate"])
        self.assertEqual("1/2", result["severity_agreement"])
        self.assertIsNone(result["tokens"])
        self.assertFalse(result["over_budget"])
        self.assertFalse(result["meets_thresholds"])

    def test_elapsed_time_is_not_a_scorable_observation(self):
        noisy = finding("slow", ["survey"], "elapsed_us", "<", 0)
        self.assertEqual("invalid", bench.score([report([noisy])], 900)["findings"][0]["status"])

    def test_a_repaired_build_session_only_yields_false_positives(self):
        result = bench.score([report([SAVE, CRATE], variant="repaired")], 900)
        self.assertEqual("control", result["session"])
        self.assertIsNone(result["coverage"])
        self.assertEqual(2, result["false_positives"])

    def test_zero_findings_have_no_rates(self):
        result = bench.score([report([])], 900)
        self.assertIsNone(result["false_positive_rate"])
        self.assertEqual(0, result["coverage"]["count"])

    def test_protocol_deviation_keeps_the_findings_but_excludes_the_comparison(self):
        trial = report([SAVE]) | {"protocol_deviations": ["An exploratory trace exceeded its action limit."]}
        result = bench.compare([trial], [report([SAVE])], 900)
        self.assertFalse(result["comparable"])
        self.assertFalse(result["baseline"]["meets_thresholds"])
        self.assertEqual(1, result["baseline"]["coverage"]["count"])
        with self.assertRaises(bench.BenchError):
            bench.score([trial | {"protocol_deviations": "unknown"}], 900)

    def test_malformed_reports_are_rejected(self):
        for broken in ([], {}, report([]) | {"build_sha256": "0"}, report([]) | {"time_spent_seconds": -1},
                       report([]) | {"findings": {}}, report([]) | {"tokens": {"input": "many"}}):
            with self.assertRaises(bench.BenchError):
                bench.score([broken], 900)
        for bad in ({}, "x", SAVE | {"commands": ["look"] * 5000}, SAVE | {"check": {"path": "ok"}},
                    SAVE | {"check": {"path": "ok", "op": "exec", "value": 1}}):
            self.assertEqual("invalid", bench.score([report([bad])], 900)["findings"][0]["status"])

    def test_combined_arm_is_the_measured_union(self):
        tokens = {"input": 10, "output": 5}
        qa = report([SAVE], seconds=500, tester="qa", tokens=tokens)
        extra = report([CRATE, SAVE], seconds=300, tester="playtester", tokens=tokens)
        result = bench.compare([qa], [qa, extra], 900)
        self.assertEqual(["collision-crates"], result["newly_found"])
        self.assertEqual(3, result["weighted_coverage_gain"])
        self.assertEqual({"input": 20, "output": 10}, result["combined"]["tokens"])
        self.assertTrue(result["comparable"], result["reasons"])

    def test_over_budget_or_different_builds_are_not_comparable(self):
        qa = report([SAVE], seconds=500)
        late = bench.compare([qa], [qa, report([CRATE], seconds=500)], 900)
        self.assertFalse(late["comparable"])
        other = bench.compare([qa], [report([CRATE], variant="repaired")], 900)
        self.assertFalse(other["comparable"])

    def test_command_line_writes_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp) / "report.json", Path(tmp) / "score.json"
            source.write_text(json.dumps(report([SAVE])))
            command = [sys.executable, "-B", str(HERE / "bench.py")]
            subprocess.run(command + ["score", "--budget-seconds", "900", str(source), "--out", str(out)],
                           check=True, capture_output=True, timeout=60)
            self.assertEqual(1, json.loads(out.read_text())["coverage"]["count"])
            failed = subprocess.run(command + ["score", "--budget-seconds", "900", str(Path(tmp) / "none")],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(2, failed.returncode)
            self.assertNotIn("Traceback", failed.stderr)


if __name__ == "__main__":
    unittest.main()
