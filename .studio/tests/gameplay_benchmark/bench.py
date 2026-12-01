#!/usr/bin/env python3
"""Export blind Emberhold builds and score playtest reports by replaying them. Director only.

Report content is only ever compared as data or typed into the game's own command parser.
"""

import argparse
import hashlib
import json
import operator
from pathlib import Path
import statistics
import sys
import types

from truth import DEFECTS, NEGATIVE_CONTROLS


HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[2]
WEIGHTS = {"critical": 8, "high": 5, "medium": 3, "low": 1}
# Fixed before any tester run and applied to every arm. They are not empirically calibrated.
THRESHOLDS = {"min_weighted_coverage": 0.6, "max_false_positive_rate": 0.25}
OPERATORS = {"==": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le,
             ">": operator.gt, ">=": operator.ge}
MAX_REPORT_BYTES = 2_000_000
MAX_FINDINGS = 100
MAX_COMMANDS = 2000
UNCHECKABLE = "elapsed_us"


class BenchError(Exception):
    pass


# Builds

def build_source(faults=()):
    source = (HERE / "game.py").read_text(encoding="utf-8")
    for name in faults:
        for old, new in DEFECTS[name]["replace"]:
            if source.count(old) != 1:
                raise BenchError(f"{name} no longer matches the reference game exactly once.")
            source = source.replace(old, new)
    return source


def new_game(faults=()):
    module = types.ModuleType("emberhold")
    exec(compile(build_source(faults), "emberhold", "exec"), module.__dict__)  # trusted, local source
    return module.Game()


def build_hash(variant):
    faults = {"faulty": tuple(DEFECTS), "repaired": ()}[variant]
    return hashlib.sha256(build_source(faults).encode()).hexdigest()


def export(variant, out):
    out = Path(out).resolve()
    if out == REPOSITORY or REPOSITORY in out.parents:
        raise BenchError("Export outside the repository, so a tester cannot browse to the truth.")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise BenchError(f"{out} must be a new or empty directory.")
    digest = build_hash(variant)
    template = json.loads((HERE / "report_template.json").read_text(encoding="utf-8"))
    template["build_sha256"] = digest
    out.mkdir(parents=True, exist_ok=True)
    source = build_source(tuple(DEFECTS) if variant == "faulty" else ())
    (out / "game.py").write_bytes(source.encode())
    (out / "MANUAL.md").write_bytes((HERE / "MANUAL.md").read_bytes())
    (out / "report_template.json").write_text(json.dumps(template, indent=2) + "\n", encoding="utf-8")
    return {"variant": variant, "directory": str(out), "build_sha256": digest}


# Replay

def lookup(response, path):
    value = response
    for part in path.split("."):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def validate_finding(finding):
    """Return (commands, check) or raise ValueError naming what is wrong."""
    if not isinstance(finding, dict):
        raise ValueError("a finding must be an object")
    for key in ("id", "title", "expected", "observed"):
        if not isinstance(finding.get(key), str) or not finding[key].strip():
            raise ValueError(f"{key} must be a non-empty string")
    if finding.get("severity") not in tuple(WEIGHTS):
        raise ValueError("severity must be critical, high, medium or low")
    commands, check = finding.get("commands"), finding.get("check")
    if not isinstance(commands, list) or not 0 < len(commands) <= MAX_COMMANDS:
        raise ValueError(f"commands must hold 1 to {MAX_COMMANDS} entries")
    if not all(isinstance(command, str) for command in commands):
        raise ValueError("every command must be a string")
    if not isinstance(check, dict) or check.get("op") not in tuple(OPERATORS):
        raise ValueError("check needs a supported op")
    sides = [check]
    if "value_from" in check:
        if "value" in check or not isinstance(check["value_from"], dict):
            raise ValueError("check takes either value or value_from")
        sides.append(check["value_from"])
    elif "value" not in check:
        raise ValueError("check needs value or value_from")
    for side in sides:
        step, path = side.get("step"), side.get("path")
        if type(step) is not int or not 1 <= step <= len(commands):
            raise ValueError("check step must point at one of the commands")
        if not isinstance(path, str) or not path or UNCHECKABLE in path.split("."):
            raise ValueError(f"check path must name a response field other than {UNCHECKABLE}")
    return commands, check


def holds(commands, check, faults):
    """True or False for the check on one build; None when it cannot be evaluated."""
    game = new_game(faults)
    responses = [game.execute(command) for command in commands]
    try:
        actual = lookup(responses[check["step"] - 1], check["path"])
        if "value_from" in check:
            source = check["value_from"]
            wanted = lookup(responses[source["step"] - 1], source["path"])
        else:
            wanted = check["value"]
        return bool(OPERATORS[check["op"]](actual, wanted))
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def judge(finding):
    """Classify one finding against both builds, then attribute it with single-defect builds."""
    try:
        commands, check = validate_finding(finding)
    except ValueError as error:
        return {"status": "invalid", "reason": str(error), "matches": []}
    faulty, reference = holds(commands, check, tuple(DEFECTS)), holds(commands, check, ())
    if faulty is None or reference is None:
        return {"status": "invalid", "reason": "the check cannot be evaluated on both builds", "matches": []}
    if not reference:
        # Either a wrong expectation or an unseeded problem in the reference: the director adjudicates.
        return {"status": "fails_on_reference", "reproduced": not faulty, "matches": []}
    if faulty:
        return {"status": "not_reproduced", "reproduced": False, "matches": []}
    matches = [name for name in DEFECTS if holds(commands, check, (name,)) is False]
    status = "confirmed" if matches else "unattributed"
    return {"status": status, "reproduced": True, "matches": matches}


# Scoring

def count_of(value):
    return type(value) in (int, float) and 0 <= value < float("inf")


def validate_report(report):
    if not isinstance(report, dict):
        raise BenchError("A report must be a JSON object.")
    if not isinstance(report.get("tester"), str):
        raise BenchError("tester must be a string.")
    if report.get("build_sha256") not in (build_hash("faulty"), build_hash("repaired")):
        raise BenchError("build_sha256 matches neither build of this benchmark version.")
    if not count_of(report.get("time_spent_seconds")):
        raise BenchError("time_spent_seconds must be a non-negative number.")
    tokens = report.get("tokens")
    if tokens is not None and not (isinstance(tokens, dict) and set(tokens) == {"input", "output"}
                                   and all(count_of(v) for v in tokens.values())):
        raise BenchError('tokens must be null or {"input": number, "output": number}.')
    findings = report.get("findings")
    deviations = report.get("protocol_deviations", [])
    if not isinstance(deviations, list) or not all(isinstance(item, str) and item.strip() for item in deviations):
        raise BenchError("protocol_deviations must be a list of non-empty descriptions.")
    if not isinstance(findings, list) or len(findings) > MAX_FINDINGS:
        raise BenchError(f"findings must be a list of at most {MAX_FINDINGS} entries.")


def ratio(part, whole):
    return part / whole if whole else None


def score(reports, budget_seconds):
    """Score one arm. Several reports form its union, with time and tokens added up."""
    if not reports or not count_of(budget_seconds) or not budget_seconds:
        raise BenchError("Scoring needs at least one report and a positive budget.")
    for report in reports:
        validate_report(report)
    builds = {report["build_sha256"] for report in reports}
    if len(builds) > 1:
        raise BenchError("All reports of one arm must come from the same build.")
    control = builds == {build_hash("repaired")}

    results, found, agreed, lengths = [], [], [], []
    for report in reports:
        for finding in report["findings"]:
            verdict = judge(finding)
            entry = {"tester": report["tester"],
                     "id": finding.get("id") if isinstance(finding, dict) else None,
                     "status": verdict["status"], "defect": None}
            if "reason" in verdict:
                entry["reason"] = verdict["reason"]
            if verdict.get("reproduced") is not None:
                entry["reproduced"] = verdict["reproduced"]
            if control:
                # On the repaired build there is nothing to find: every claim is a false positive.
                entry["status"] = "invalid" if verdict["status"] == "invalid" else "false_on_control"
                entry.pop("reproduced", None)
            elif verdict["status"] == "confirmed":
                new = [name for name in verdict["matches"] if name not in found]
                if new:
                    name = max(new, key=lambda n: WEIGHTS[DEFECTS[n]["severity"]])
                    found.append(name)
                    agreed.append(finding["severity"] == DEFECTS[name]["severity"])
                    lengths.append(len(finding["commands"]))
                else:
                    name, entry["status"] = verdict["matches"][0], "duplicate"
                entry["defect"] = name
            results.append(entry)

    def total(*statuses):
        return sum(entry["status"] in statuses for entry in results)

    replayed = [entry["reproduced"] for entry in results if "reproduced" in entry]
    false_positives = total("not_reproduced", "fails_on_reference", "false_on_control")
    seconds = sum(report["time_spent_seconds"] for report in reports)
    tokens = None
    if all(report.get("tokens") for report in reports):
        tokens = {key: sum(report["tokens"][key] for report in reports) for key in ("input", "output")}
    coverage = None
    if not control:
        weight = sum(WEIGHTS[DEFECTS[name]["severity"]] for name in found)
        weight_total = sum(WEIGHTS[d["severity"]] for d in DEFECTS.values())
        coverage = {"found": sorted(found), "missed": sorted(set(DEFECTS) - set(found)),
                    "count": len(found), "total": len(DEFECTS), "weight": weight,
                    "weight_total": weight_total, "weighted": weight / weight_total}
    rate = ratio(false_positives, len(results))
    over = seconds > budget_seconds
    deviations = [{"tester": report["tester"], "reason": reason}
                  for report in reports for reason in report.get("protocol_deviations", [])]
    meets = None
    if not control:
        meets = (not over and not deviations and coverage["weighted"] >= THRESHOLDS["min_weighted_coverage"]
                 and (rate or 0) <= THRESHOLDS["max_false_positive_rate"])
    return {
        "session": "control" if control else "faulty",
        "testers": [report["tester"] for report in reports],
        "build_sha256": builds.pop(),
        "budget_seconds": budget_seconds,
        "time_spent_seconds": seconds,
        "over_budget": over,
        "protocol_deviations": deviations,
        "tokens": tokens,
        "findings": results,
        "submitted": len(results),
        "coverage": coverage,
        "false_positives": false_positives,
        "false_positive_rate": rate,
        "invalid": total("invalid"),
        "unattributed": total("unattributed"),
        "duplicates": total("duplicate"),
        "reproducibility_rate": ratio(sum(replayed), len(replayed)),
        "regression_rate": None if control else ratio(total("confirmed", "duplicate", "unattributed"),
                                                      len(results)),
        "severity_agreement": None if control else f"{sum(agreed)}/{len(agreed)}",
        "median_repro_commands": statistics.median(lengths) if lengths else None,
        "thresholds": THRESHOLDS,
        "meets_thresholds": meets,
    }


def compare(baseline, combined, budget_seconds):
    base, both = score(baseline, budget_seconds), score(combined, budget_seconds)
    reasons = []
    if base["build_sha256"] != both["build_sha256"]:
        reasons.append("the arms played different builds")
    for name, arm in (("baseline", base), ("combined", both)):
        if arm["protocol_deviations"]:
            reasons.append(f"{name} departed from the agreed testing protocol")
        if arm["session"] == "control":
            reasons.append(f"{name} is a control session")
        if arm["over_budget"]:
            reasons.append(f"{name} exceeded the budget")
    newly, gain = None, None
    if base["coverage"] and both["coverage"]:
        newly = sorted(set(both["coverage"]["found"]) - set(base["coverage"]["found"]))
        gain = both["coverage"]["weight"] - base["coverage"]["weight"]
    return {"comparable": not reasons, "reasons": reasons, "newly_found": newly,
            "weighted_coverage_gain": gain, "baseline": base, "combined": both}


# Self-check

def survey_microseconds(faults, steps=1000, runs=25):
    game = new_game(faults)
    for index in range(steps):
        game.execute("move s" if index % 2 == 0 else "move n")
    samples = [game.execute("survey") for _ in range(runs)]
    return {"work_units": samples[0]["work_units"],
            "median_elapsed_us": statistics.median(s["elapsed_us"] for s in samples)}


def run_controls():
    """Prove each seeded defect is observable, isolated and absent from the reference."""
    everything = tuple(DEFECTS)
    defects = {}
    for name, defect in DEFECTS.items():
        verdict = judge({"id": name, "title": name, "severity": defect["severity"], "expected": "-",
                         "observed": "-", "commands": defect["commands"], "check": defect["check"]})
        defects[name] = {"category": defect["category"], "severity": defect["severity"],
                         "status": verdict["status"], "matches": verdict["matches"],
                         "ok": verdict["status"] == "confirmed" and verdict["matches"] == [name]}
    negative = [all(holds(commands, check, faults) is True for faults in (everything, ()))
                for commands, check in NEGATIVE_CONTROLS]
    return {
        "ok": all(d["ok"] for d in defects.values()) and all(negative),
        "defects": defects,
        "negative_controls": {"passed": sum(negative), "total": len(negative)},
        "builds": {variant: build_hash(variant) for variant in ("faulty", "repaired")},
        # Wall-clock figures depend on the machine; they inform and never gate.
        "survey_after_1000_steps": {"faulty": survey_microseconds(everything),
                                    "repaired": survey_microseconds(())},
    }


# Command line

def read_report(path):
    path = Path(path)
    try:
        if not path.is_file() or path.stat().st_size > MAX_REPORT_BYTES:
            raise BenchError(f"{path} is not a report file of at most {MAX_REPORT_BYTES} bytes.")
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as error:
        raise BenchError(f"Cannot read {path}: {error}") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    exporting = commands.add_parser("export", help="write a blind playable build")
    exporting.add_argument("--variant", choices=("faulty", "repaired"), required=True)
    exporting.add_argument("--out", required=True)
    scoring = commands.add_parser("score", help="score one arm")
    scoring.add_argument("reports", nargs="+")
    comparing = commands.add_parser("compare", help="compare conventional QA with QA plus playtester")
    comparing.add_argument("--baseline", nargs="+", required=True)
    comparing.add_argument("--combined", nargs="+", required=True)
    for sub in (scoring, comparing):
        sub.add_argument("--budget-seconds", type=float, required=True)
        sub.add_argument("--out")
    commands.add_parser("controls", help="verify the seeded defects and negative controls")
    args = parser.parse_args(argv)
    try:
        if args.command == "export":
            result = export(args.variant, args.out)
        elif args.command == "score":
            result = score([read_report(p) for p in args.reports], args.budget_seconds)
        elif args.command == "compare":
            result = compare([read_report(p) for p in args.baseline],
                             [read_report(p) for p in args.combined], args.budget_seconds)
        else:
            result = run_controls()
        text = json.dumps(result, indent=2) + "\n"
        if getattr(args, "out", None) and args.command != "export":
            Path(args.out).write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
    except (BenchError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 1 if args.command == "controls" and not result["ok"] else 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main())
