#!/usr/bin/env python3
"""Validate, deduplicate and rank adversarial playtest findings.

Input: a JSON list of findings (see references/session-template.md for the fields).
Output: the ranked list, or the reasons a finding is not yet actionable. A finding is
actionable only when another person can replay it: it names the build, the exact
inputs or seed, what was expected, what happened and how often it reproduced.

    python3 scripts/triage_findings.py findings.json   # exit 1 if any finding is invalid
    python3 scripts/triage_findings.py --demo          # self-check on built-in samples

Reads one local file; writes nothing.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

REQUIRED = ("id", "build", "skill", "category", "severity", "repro", "expected", "observed", "rate")
CATEGORIES = {"exploit", "softlock", "sequence-break", "crash", "physics", "save",
              "performance", "economy", "authority", "other"}
SEVERITY = {"blocker": 0, "major": 1, "minor": 2, "polish": 3}
RATE = re.compile(r"^(\d+)/(\d+)$")
MAX_FINDINGS = 1_000


def problems(finding) -> list[str]:
    if not isinstance(finding, dict):
        return ["not an object"]
    found = [f"missing {k}" for k in REQUIRED if not str(finding.get(k, "")).strip()]
    if finding.get("category") and finding["category"] not in CATEGORIES:
        found.append(f"unknown category {finding['category']!r}")
    if finding.get("severity") and finding["severity"] not in SEVERITY:
        found.append(f"unknown severity {finding['severity']!r}")
    match = RATE.match(str(finding.get("rate", "")))
    if finding.get("rate") and (not match or int(match[2]) == 0 or int(match[1]) > int(match[2])):
        found.append("rate must be k/n with 0 <= k <= n and n > 0")
    if finding.get("expected") and finding.get("expected") == finding.get("observed"):
        found.append("expected and observed are identical")
    return found


def triage(findings):
    if not isinstance(findings, list) or len(findings) > MAX_FINDINGS:
        return [], [("input", [f"expected a list of at most {MAX_FINDINGS} findings"])]
    invalid = [(str(f.get("id", "?")) if isinstance(f, dict) else "?", p)
               for f in findings if (p := problems(f))]
    valid = [f for f in findings if not problems(f)]
    merged = {}
    for f in valid:
        key = (f["category"], f.get("signature") or f["observed"].strip().lower())
        if key in merged:
            merged[key].setdefault("duplicates", []).append(f["id"])
        else:
            merged[key] = dict(f)

    def rank(f):
        k, n = map(int, RATE.match(f["rate"]).groups())
        return SEVERITY[f["severity"]], -k / n, f["id"]

    return sorted(merged.values(), key=rank), invalid


SAMPLES = [
    {"id": "F1", "build": "0.4.2+3f1c", "skill": "gameplay-exploit-discovery", "category": "exploit",
     "severity": "major", "repro": "attack, cancel, attack", "expected": "second hit blocked by cooldown",
     "observed": "two hits two ticks apart", "rate": "10/10", "signature": "cancel-resets-cooldown"},
    {"id": "F2", "build": "0.4.2+3f1c", "skill": "progression-breaking", "category": "softlock",
     "severity": "blocker", "repro": "cellar key -> treasure door", "expected": "boss door still openable",
     "observed": "no key left for boss door", "rate": "3/3"},
    {"id": "F3", "build": "0.4.2+3f1c", "skill": "adversarial-playtesting", "category": "exploit",
     "severity": "major", "repro": "attack, cancel, attack (pad)", "expected": "cooldown",
     "observed": "double hit", "rate": "4/5", "signature": "cancel-resets-cooldown"},
]
BROKEN = [{"id": "F9", "build": "", "skill": "fuzz-testing", "category": "glitch", "severity": "major",
           "repro": "seed 7", "expected": "x", "observed": "x", "rate": "5/0"}]


def main(argv) -> int:
    parser = argparse.ArgumentParser(description="Validate, merge and rank local playtest findings.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("findings", nargs="?", type=Path, help="JSON file containing a list of findings")
    mode.add_argument("--demo", action="store_true", help="check the built-in sample findings")
    args = parser.parse_args(argv[1:])
    if args.demo:
        ranked, invalid = triage(SAMPLES)
        _, rejected = triage(BROKEN)
        if ([f["id"] for f in ranked] != ["F2", "F1"] or ranked[1].get("duplicates") != ["F3"]
                or invalid or not rejected or len(rejected[0][1]) != 4):
            print(f"FAIL: ranked={ranked} invalid={invalid} rejected={rejected}")
            return 1
        print("OK: duplicates merged, blocker ranked first, incomplete finding rejected with 4 reasons")
        return 0
    try:
        findings = json.loads(args.findings.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"cannot read findings: {error}")
        return 2
    ranked, invalid = triage(findings)
    for f in ranked:
        dup = f" (also {', '.join(f['duplicates'])})" if f.get("duplicates") else ""
        print(f"{f['severity']:8} {f['rate']:>6} {f['category']:14} {f['id']}: {f['observed']}{dup}")
    for ident, reasons in invalid:
        print(f"NOT ACTIONABLE {ident}: {'; '.join(reasons)}")
    return 1 if invalid else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
