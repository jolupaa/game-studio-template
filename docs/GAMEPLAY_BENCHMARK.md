# Gameplay playtest benchmark

A small deterministic game (Emberhold, Python 3.10+ standard library) for measuring what an on-demand playtester finds. This page is for the director. **Do not give it, or anything under `.studio/tests/gameplay_benchmark/`, to a tester.**

The playable build carries seven game-logic defects, one each in collision, progression, saving, invalid gameplay state, economy stacking, performance and scheduled-action timing. The repaired build is the reference game. There are no networking or security flaws and nothing to exploit outside the game.

## Commands

Run from the repository root with `B=.studio/tests/gameplay_benchmark/bench.py`.

| Command | Result |
|---|---|
| `python3 $B controls` | Release self-check. Exits 1 unless every seeded defect reproduces in isolation, is absent from the reference, and all negative controls hold on both builds. |
| `python3 $B export --variant faulty --out DIR` | Playable build for testing. `DIR` must be new or empty and outside the repository. |
| `python3 $B export --variant repaired --out DIR` | Repaired build, for negative-control sessions and fix verification. |
| `python3 $B score --budget-seconds N REPORT... [--out FILE]` | Score one arm. Several reports form their union. |
| `python3 $B compare --budget-seconds N --baseline REPORT... --combined REPORT... [--out FILE]` | Score two arms and the difference between them. |

An export contains only `game.py`, `MANUAL.md` and `report_template.json`. Both variants share the manual and banner. `export` prints the build's SHA-256, which the template already holds and the scorer uses to tell the builds apart. Without `--out`, results go to standard output. Input errors exit 2.

Tests: `python3 -B .studio/tests/test_gameplay_benchmark.py`. The same file runs with `studio.py test`.

## Running a comparison

1. Run `controls`.
2. Decide the arm budget, tester briefs and thresholds before any session starts.
3. Export the faulty build once per tester, each into its own directory. Give a tester only that directory, with this brief: *Play the game as described in MANUAL.md. Within the time budget, report behaviour that contradicts the manual in a copy of report_template.json. Do not read game.py or anything outside this directory.* Add no hints about categories, counts or strategies.
4. **Baseline:** conventional QA alone, with the whole budget. **Combined:** conventional QA plus the playtester, each in a fresh session that has not seen the other's work. For an equal-budget comparison, split the same total between them (for example 1800 s against 900 s + 900 s). `compare` adds the times in each arm and compares each sum with `--budget-seconds`.
5. Optionally export the repaired build to a separate tester as a negative control, and score that report on its own.
6. Replace self-reported `time_spent_seconds` with your own measurement. Set `tokens` only from provider usage records, otherwise leave `null`.
7. Run `compare` and keep the reports, outputs, build hashes, models and commit together.

Only observed reports count. Never write or edit findings on a tester's behalf, and never present the self-check sequences as a tester's result.

Audit exploration as well as submitted reproductions. Preserve every trace and runner receipt. Record any breach of blinding, the execution method or resource limits in the report's optional `protocol_deviations` list. The scorer retains the findings and flags the comparison as ineligible. Run a fresh blind session to replace an ineligible measurement. When testing in a Studio worktree, remove the benchmark sources, previous evaluations and any answer-bearing documentation from the disposable project before its first commit.

## Report format

See `report_template.json` and "Reporting what you observe" in the manual. Each finding holds `id`, `title`, `severity`, `expected`, `observed`, `commands` and one `check` that states the correct behaviour:

```json
{"step": 6, "path": "pack.ore", "op": "==", "value_from": {"step": 4, "path": "pack.ore"}}
```

Limits: 2,000,000 bytes per report, 100 findings, 2,000 commands per finding. Report text is never executed. Commands only go to the game's own parser, and checks use six comparison operators.

## How findings are judged

Each finding is replayed from a fresh start on the faulty build, the reference, and seven builds that each hold one defect. Matching uses behaviour only; titles and prose are never matched.

| Status | Check on faulty | Check on reference | Meaning |
|---|---|---|---|
| `confirmed` | fails | holds | Credited to the single-defect build that also fails it |
| `duplicate` | fails | holds | That defect was already credited in this arm |
| `unattributed` | fails | holds | No single defect explains it. Review by hand; no coverage credit |
| `not_reproduced` | holds | holds | **False positive** |
| `fails_on_reference` | either | fails | **False positive**: wrong expectation, or an unknown problem in the reference. Review by hand |
| `false_on_control` | any | any | **False positive**: any claim in a repaired-build session |
| `invalid` | | | Malformed, or the check cannot be evaluated on both builds |

A finding earns credit for one defect at most. If several match, the heaviest uncredited one wins.

## Output

| Field | Definition |
|---|---|
| `coverage.count` / `total` | Distinct seeded defects confirmed |
| `coverage.weighted` | Confirmed weight over total weight: critical 8, high 5, medium 3, low 1. Weights come from the truth, not the tester's severity |
| `false_positive_rate` | False positives over all submitted findings; `null` with none |
| `reproducibility_rate` | Replayable findings whose check fails on the tested seeded build |
| `regression_rate` | Findings usable as regression tests (fail on faulty, pass on reference) over all submitted |
| `severity_agreement` | Credited findings whose severity equals the truth |
| `median_repro_commands` | Median sequence length of credited findings |
| `time_spent_seconds`, `over_budget`, `tokens` | Sums over the arm. `tokens` is `null` unless every report measured them |
| `meets_thresholds` | Weighted coverage at least 0.6, false-positive rate at most 0.25, within budget and with no recorded protocol deviation |

Duplicates count in the denominators, so repeating a finding cannot add coverage. `compare` also gives `newly_found`, `weighted_coverage_gain`, and `comparable` with `reasons`. An arm over budget, a control session or different builds make the comparison not comparable.

The thresholds are fixed in `bench.py`, apply equally to every arm and were chosen without calibration data. `meets_thresholds` is not the release decision.

## Performance and time

Survey cost is judged by `work_units`, which is deterministic. `elapsed_us` is measured wall-clock time: it varies between machines and runs and cannot be used in a check. `controls` reports the median survey time after 1,000 steps for both builds as context. At this game's size the times are tens of microseconds, so they demonstrate no user-visible slowdown.

## Limits and unknowns

- **Blinding is procedural.** `game.py` is readable, and a worker in an Orca worktree of this repository can open the truth. Run testers where only the exported directory is available if that matters, check their transcripts for reads, and discard contaminated sessions.
- A tester who holds both exports can compare them. Give each tester one.
- Seven small seeded defects in one small game do not predict results on a real project.
- One session per arm is an anecdote. Agent runs vary, so repeat sessions before drawing conclusions.
- Union coverage can only equal or exceed that of any report it contains. Judge the combined arm against an equal-budget baseline, and look at its false positives and cost too.
- A confirmed check shows that behaviour differs where the tester claimed it should hold. It does not show that the tester understood the cause.
- The reference is tested, not proven free of defects. Treat `fails_on_reference` and `unattributed` as open until reviewed.
- Fun, readability and accessibility are not measured.

## Changing the game

`game.py` is the reference. `truth.py` derives the faulty build by exact replacement and stops if a pattern no longer matches once. Any change to the game changes the build hashes, so reports from earlier builds are rejected. Rerun `controls` and the tests, and update the manual in the same change.

The [recorded Emberhold evaluation](evaluations/emberhold/README.md) includes the blind reports, token and time measurements, trace audit, pilot exclusions and reproducible scores.
