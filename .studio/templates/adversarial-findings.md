# Adversarial review report

Submit one `report.json` in your assigned write folder, with its logs and captures beside it. The release gate reads the JSON; notes in prose do not count. Full rules: `docs/RELEASE_GATE.md`. QA uses the same format with `"role": "qa"`, `QA-` finding IDs, and no playtest object.

## Before you start

- Confirm that the candidate revision and artifact SHA-256 match your task's `playtest` object.
- Start each log with the artifact's hash, then append the output: `sha256sum build/game.zip > run.log` followed by `<command> >> run.log 2>&1`. Record the exit code.
- Stay local and inside the authorized scope. Do not reproduce attacks against networks or third-party services. Keep personal data and secrets out of evidence.

## Rules

- `kind: "executed"` means you ran the build. Reading code or checking a status is `"static"` and proves no behavior.
- A failed check links at least one finding. A suspicion you did not reproduce goes in `hypotheses`.
- List everything you did not exercise in `untested`, and what could still go wrong in `risks`.
- Finding IDs start with `ADV-`, are permanent, and are never reused. `revision` is where the defect was first found.
- Severity: `critical` (progress blocker, corruption, data loss), `high`, `medium`, `low`. Priority: `blocker`, `high`, `medium`, `low`. An open `critical` or `blocker` finding stops the release.
- To close a finding corrected in production, set `status: "fixed"`, `fix_revision`, and `retest` pointing to a passing executed check that lists the finding.
- To close one that needs no production change, set `status: "resolved"`, explain why in `resolution`, and add the same passing `retest`.
- Re-list every open blocker named in your task, and every finding of an earlier failed review of this same candidate, with its original `id`, `origin`, and `revision`.
- Report `"verdict": "fail"` when the candidate should not ship. That still counts as a finished task.

## Report

Replace every example value. Hashes are full: 40 hex characters for Git, 64 for SHA-256.

```json
{
  "schema": "studio-review/1",
  "role": "adversarial",
  "task": "task_0123456789ab",
  "dispatch": "ctx_0123456789ab",
  "candidate": {
    "revision": "1111111111111111111111111111111111111111",
    "version": "0.1.0",
    "artifact_sha256": "2222222222222222222222222222222222222222222222222222222222222222"
  },
  "environment": {"os": "Linux 6.8", "hardware": "x86_64, 16 GB", "configuration": "release, default settings"},
  "verdict": "pass",
  "checks": [
    {
      "id": "C-1",
      "kind": "executed",
      "description": "Interrupt the game while it writes a save, then load it",
      "steps": ["Start a new game", "Trigger a manual save", "End the process during the write", "Restart and load"],
      "expected": "The previous save or the new save loads",
      "actual": "The previous save loads",
      "result": "pass",
      "finding_ids": ["ADV-1"],
      "evidence": [
        {"path": "studio-project/reviews/0.1.0/adversarial/save.log",
         "sha256": "3333333333333333333333333333333333333333333333333333333333333333"}
      ]
    }
  ],
  "findings": [
    {
      "id": "ADV-1",
      "origin": "adversarial",
      "title": "Interrupted save corrupts the slot",
      "description": "Ending the process during a save left a truncated file that replaced the good one.",
      "severity": "critical",
      "priority": "blocker",
      "revision": "4444444444444444444444444444444444444444",
      "version": "0.0.9",
      "environment": {"os": "Linux 6.8", "configuration": "release"},
      "preconditions": ["One valid save exists"],
      "steps": ["Trigger a manual save", "End the process during the write", "Restart and load"],
      "expected": "The previous save or the new save loads",
      "actual": "The slot reports corruption and progress is gone",
      "frequency": "3 of 10 attempts",
      "evidence": [
        {"path": "studio-project/reviews/0.0.9/adversarial/corruption.log",
         "sha256": "5555555555555555555555555555555555555555555555555555555555555555"}
      ],
      "impact": "Players lose all progress",
      "regression": {"is_regression": true, "check": "Interrupt a save ten times and load after each"},
      "status": "fixed",
      "fix_revision": "6666666666666666666666666666666666666666",
      "retest": {"status": "passed", "check_id": "C-1"}
    }
  ],
  "hypotheses": [
    {"id": "H-1", "description": "Two saves in the same frame may interleave",
     "how_to_test": "Bind save to a repeating input and compare file contents"}
  ],
  "untested": [
    {"area": "Disk full", "reason": "No isolated volume available", "risk": "A failed write may go unreported"}
  ],
  "risks": [
    {"description": "Only one platform was exercised", "severity": "medium"}
  ]
}
```
