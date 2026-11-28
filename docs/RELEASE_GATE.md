# Release quality gate

`release-check` decides whether one exact build may be released. It needs two successful, separate native Orca dispatches in the same Run, one with role `qa` and one with role `adversarial`, each delivering committed evidence about that build. It only reads Git, files, and Orca. A completed task status or a static check is never enough.

```sh
python .studio/scripts/studio.py release-check studio-project/releases/0.1.0.json
python .studio/scripts/studio.py release-check studio-project/releases/0.1.0.json --run RUN_ID
```

The command prints JSON and exits with `0` when the gate passes and `1` when it fails. `failures` lists the reasons. `open_findings`, `hypotheses`, `untested`, `risks`, and `untracked_reviews` are for the person approving the release to read. `finish --release MANIFEST` applies the same gate before closing a Run; ordinary `finish` is unchanged. Passing the gate does not authorize publication.

## Steps

1. **Director: freeze the candidate.** Commit the source, build the package, and record its SHA-256. The artifact is a non-empty regular file at a relative path inside the project. From here on, commit changes only under `studio-project/`; any other change requires a new candidate.
2. **Director: create two tasks** with roles `qa` and `adversarial` and separate `writes` folders, for example `studio-project/reviews/0.1.0/qa` and `studio-project/reviews/0.1.0/adversarial`. Put the revision, version, artifact path and hash, and every earlier blocker ID in the context. A worktree does not contain ignored build output, so give the absolute path of the artifact. The adversarial task also carries a `playtest` object whose `candidate`, `artifact`, and `artifact_sha256` equal the manifest values.
3. **Each reviewer: run the build** and write `report.json` and its evidence in the assigned folder. See the [report template](../.studio/templates/adversarial-findings.md).
4. **Each reviewer: deliver one commit** (not a merge) that contains the report and all new executed evidence and nothing outside the write scope. Use `git add -f` if an ignore rule hides a log.
5. **Each reviewer: report completion** with the repository path of the report and the full delivery commit SHA in the body. Use the IDs from your own dispatch. `--outcome succeeded` means the review was finished, even when the verdict is `fail`.

   ```sh
   orca orchestration send --type worker_done --outcome succeeded \
     --task-id TASK_ID --dispatch-id DISPATCH_ID --from SESSION_ID \
     --report-path studio-project/reviews/0.1.0/qa/report.json \
     --files-modified studio-project/reviews/0.1.0/qa/report.json,studio-project/reviews/0.1.0/qa/run.log \
     --subject "QA review finished" --body "Delivery commit 0123456789012345678901234567890123456789. Verdict pass. Gamepad untested."
   ```

6. **Director: integrate without editing** the delivered files (merge or cherry-pick). Keep the worker branches until the release is closed, because the gate reads the original commits.
7. **Director: commit the manifest**, release the workers, and run `release-check`.

## Manifest

Save it under `studio-project/releases/` and commit it.

```json
{
  "schema": "studio-release/1",
  "run": "run_0123456789ab",
  "candidate": {
    "revision": "1111111111111111111111111111111111111111",
    "version": "0.1.0",
    "artifact": "build/game.zip",
    "artifact_sha256": "2222222222222222222222222222222222222222222222222222222222222222"
  },
  "reviews": {
    "qa": {
      "task": "task_aaaaaaaaaaaa",
      "dispatch": "ctx_aaaaaaaaaaaa",
      "commit": "7777777777777777777777777777777777777777",
      "report": "studio-project/reviews/0.1.0/qa/report.json"
    },
    "adversarial": {
      "task": "task_bbbbbbbbbbbb",
      "dispatch": "ctx_bbbbbbbbbbbb",
      "commit": "8888888888888888888888888888888888888888",
      "report": "studio-project/reviews/0.1.0/adversarial/report.json"
    }
  }
}
```

## Report

```json
{
  "schema": "studio-review/1",
  "role": "qa",
  "task": "task_aaaaaaaaaaaa",
  "dispatch": "ctx_aaaaaaaaaaaa",
  "candidate": {
    "revision": "1111111111111111111111111111111111111111",
    "version": "0.1.0",
    "artifact_sha256": "2222222222222222222222222222222222222222222222222222222222222222"
  },
  "environment": {"os": "Linux 6.8", "hardware": "x86_64"},
  "verdict": "pass",
  "checks": [
    {
      "id": "C-1",
      "kind": "executed",
      "description": "Smoke test the package",
      "command": "build/game.zip --smoke",
      "exit_code": 0,
      "expected": "The main menu loads and the process exits cleanly",
      "actual": "As expected",
      "result": "pass",
      "finding_ids": [],
      "evidence": [
        {"path": "studio-project/reviews/0.1.0/qa/run.log",
         "sha256": "3333333333333333333333333333333333333333333333333333333333333333"}
      ]
    },
    {
      "id": "C-2",
      "kind": "executed",
      "description": "Rebind jump, restart, and jump",
      "steps": ["Rebind jump to K", "Restart", "Press K"],
      "expected": "The character jumps",
      "actual": "The binding reverted to Space",
      "result": "fail",
      "finding_ids": ["QA-1"],
      "evidence": [
        {"path": "studio-project/reviews/0.1.0/qa/rebind.log",
         "sha256": "4444444444444444444444444444444444444444444444444444444444444444"}
      ]
    }
  ],
  "findings": [
    {
      "id": "QA-1",
      "origin": "qa",
      "title": "Rebound controls reset on restart",
      "description": "A custom jump binding is not persisted.",
      "severity": "medium",
      "priority": "medium",
      "revision": "1111111111111111111111111111111111111111",
      "version": "0.1.0",
      "environment": {"os": "Linux 6.8"},
      "preconditions": ["Default settings"],
      "steps": ["Rebind jump to K", "Restart", "Press K"],
      "expected": "The character jumps",
      "actual": "Nothing happens",
      "frequency": "5 of 5",
      "evidence": [
        {"path": "studio-project/reviews/0.1.0/qa/rebind.log",
         "sha256": "4444444444444444444444444444444444444444444444444444444444444444"}
      ],
      "impact": "Players must rebind after every launch",
      "regression": {"is_regression": false, "check": "Rebind, restart, and use the binding"},
      "status": "open",
      "retest": {"status": "not_run"}
    }
  ],
  "hypotheses": [],
  "untested": [{"area": "Gamepad", "reason": "No device", "risk": "Controller input may be broken"}],
  "risks": []
}
```

All fields shown are required, except that an executed check uses either `command` with `exit_code` or `steps`, and a fixed finding adds `fix_revision` and `retest.check_id`. `retest.status` is `not_run`, `passed`, or `failed`. A check with `kind: "static"` needs only `id`, `description`, `result`, and `finding_ids`.

## What fails the gate

| Area | Failure |
|---|---|
| Candidate | The revision is not in the current branch, files outside `studio-project/` changed after it, or the artifact bytes differ from the recorded hash |
| Native records | Missing role, task or dispatch from another Run, wrong role, not the latest attempt, unsuccessful or manually completed task, `worker_done` from another sender or without the report path and commit SHA |
| Independence | Shared task, dispatch, worker, commit, report, or identical executed evidence |
| Delivery | A file outside the write scope, a merge commit, a report or executed log not produced by the delivery commit or changed afterwards |
| Evidence | Missing, empty, uncommitted, outside `studio-project/`, a URL, a symbolic link or submodule, a Git LFS pointer, a hash mismatch, or an executed check with no log containing the artifact SHA-256 |
| Report | Schema violation, different candidate, no passing executed check, failed check without a finding, unrun check without an `untested` entry, verdict `fail` |
| Findings | Open `critical` or `blocker`; `fixed` without a `fix_revision` after the found revision and inside the candidate, or without a passing executed retest on this candidate |
| History | An earlier blocker not re-listed and retested, a changed found revision, a failed review of the same candidate, a review still running or unreadable |

Open findings below `critical` and `blocker` do not fail the gate. The approver accepts or rejects them.

Each role is verified on its own, so one clean review never compensates for the other.

## Earlier blockers

The gate collects blockers from the structured fields of every `studio-review/1` report ever committed under `studio-project/reviews/` on any local ref, plus other review deliveries of the same Run. Deleting a file, downgrading severity, or leaving a branch unmerged does not clear an ID. Every such blocker must appear as `fixed` with a passing retest in at least one of the two current reports, and neither may contradict it. This applies to every later release, so each blocker becomes a permanent release regression check. Either role may retest a finding from either role; list it with its original `id`, `origin`, and `revision`.

A mistaken `fail` verdict or blocker cannot be edited away. Retest a blocker, or build a new candidate after a failed verdict.

## Python interface

```python
import release_gate

release_gate.register(subparsers)                      # adds release-check
result = release_gate.evaluate(root, manifest, run=run_id)   # dict; never raises for a failed gate
release_gate.require(root, manifest, run=run_id)             # raises release_gate.ReleaseError
```

`evaluate` and `require` also accept `project_dir` (default `studio-project`; pass the configured value) and `call` (the Orca adapter, replaced in tests).

## Limits

- The gate checks provenance and consistency. It cannot prove that a log came from really running the build or that manual steps were performed. Review the evidence before approving.
- Anyone with write access to Git and Orca on this machine can fabricate records. Commits are not signed.
- Only defects recorded in the report format are tracked. Earlier reviews that submitted no structured report are listed in `untracked_reviews`; read them yourself.
- History covers refs that still exist in this repository. A shallow clone or a deleted, unmerged branch loses records.
- `release-check` does not confirm that workers were released; `finish` does.
