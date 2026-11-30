# Run the studio as director

Use an initialized project open in Orca, with the files workers will need already committed to Git. Run the CLI from that checkout. Substitute the IDs returned by your own session in the examples.

```sh
python .studio/scripts/studio.py run "Validate a deliverable contract"
python .studio/scripts/studio.py task .studio/local/contract.json
python .studio/scripts/studio.py dispatch TASK_ID
python .studio/scripts/studio.py status
```

The example below shows a minimal contract for `task`. A director can generate these files automatically. Each write path identifies a specific file or directory within the project. An empty list allows read-only access. Each string in `deps` must be an ID from the same Run.

```json
{
  "title": "Review the brief",
  "role": "designer",
  "objective": "Identify a testable hypothesis in the brief.",
  "context": "Use studio-project/brief.md from the starting commit.",
  "scope": "The first design hypothesis.",
  "writes": [],
  "deps": [],
  "deliverables": "Report one hypothesis to the director.",
  "constraints": "Read local files only and use no new resources.",
  "acceptance": "Include an observable outcome.",
  "verification": "The director checks the hypothesis against the brief."
}
```

`task` creates the task and its dependencies in Orca. Submitting the same contract again returns the same ID. By default, up to three workers can run in addition to the director. Each launch uses the effective provider, model, and effort, along with the project repository and the verified branch. A local lock serializes launch decisions. Independent tasks can run concurrently, even when they use the same role. The CLI checks path ownership, dependencies, and retries before calling the native API. The director's selection incorporates local configuration changes.

Model choices come from the role's effective configuration. A contract cannot set `provider`, `model`, or `effort`; change the role in `.studio/local/team.yaml` instead. [Local overrides](CUSTOMIZATION.md#local-overrides)

## Adversarial tasks

Assign the `adversarial` role when a change carries risk, and always for a release candidate. The contract adds a `playtest` object. `trigger` names the primary reason for the task. Choose one of: `mechanic`, `integration`, `progression`, `save`, `physics`, `economy`, `multiplayer`, `architecture`, `release`, and `defect`. `phase` is `discovery` for a first pass and `retest` for checking fixes. Every adversarial task supplies the candidate and artifact. `candidate` is the 40-character revision, `artifact` is the repository-relative path of the regular file under test, and `artifact_sha256` is its 64-character hash. For a release, all three must match the manifest.

```json
{
  "title": "Adversarial review of 0.1.0",
  "role": "adversarial",
  "objective": "Try to break candidate 0.1.0 through normal play and report structured findings.",
  "context": "Candidate 1111111111111111111111111111111111111111, artifact build/game.zip at /abs/path/build/game.zip. Earlier blockers: none.",
  "scope": "Save, progression and economy of the single-player campaign. Local build only.",
  "writes": ["studio-project/reviews/0.1.0/adversarial"],
  "deps": [],
  "deliverables": "report.json and its logs in the write folder, in one commit.",
  "constraints": "Game-only inputs and the project's own build. No network probing or third-party targets. Stay within playtest_budget.",
  "acceptance": "Every check is executed or listed as untested; every failed check links a finding.",
  "verification": "release-check reads the report and evidence.",
  "playtest": {
    "phase": "discovery",
    "trigger": "release",
    "candidate": "1111111111111111111111111111111111111111",
    "artifact": "build/game.zip",
    "artifact_sha256": "2222222222222222222222222222222222222222222222222222222222222222"
  }
}
```

Give QA a separate task with its own write folder, and no `playtest` object. The two reviews must not share a task, dispatch, worker, commit, or evidence. In multiplayer games the adversarial playtester checks authority and ownership defensively: it reviews RPC and replication code and asserts on synthetic, local game-state records. It does not send traffic to servers or probe networks.

Each adversarial report states what was in scope and what was not, the budget used against `playtest_budget`, and the engine capabilities that were really available (for example a headless runner, an MCP editor bridge, or only static reading). Anything it could not run goes under `untested` with the reason. [Report template](../.studio/templates/adversarial-findings.md) · [Adversarial skills](ADVERSARIAL_SKILLS.md) · [Gameplay replay](GAMEPLAY_REPLAY.md)

## Corrective loop

When a review reports a finding, assign the fix to the owning role in a new task. Then assign a `retest` task to the role that found it, or to the other reviewer, with the finding IDs in the context. The retest lists each finding with its original `id`, `origin`, and `revision`, and sets `fixed` with `fix_revision`, or `resolved` with a reason, together with a passing executed check. A fix changes the build, so a release candidate needs a new candidate revision, a new artifact hash, and fresh QA and adversarial reviews. Keep each cycle within `max_retries`. When the budget runs out, the director narrows the scope, changes the approach, or escalates to the owner. [Acceptance and review](../.studio/protocols/quality.md)

## Messages and review

Send questions to `dispatch:DISPATCH_ID` using `orca orchestration send --environment local --to dispatch:DISPATCH_ID --type question --subject "Question" --body "Your specific question" --json`. The recipient responds with `reply --id MESSAGE_ID`. Read the result and evidence with `orca orchestration task-list --environment local --run RUN_ID --full --json`. If you need a native approval gate, see `gate-create --help` and `gate-resolve --help` under `orca orchestration`. Only the owner can grant permissions outside the assignment. [Communication protocol](../.studio/protocols/communication.md)

## Recovery

Open the same checkout, start or reuse the director session, and run `resume`. The CLI checks the workspace, queries Orca, reconnects the coordinator with `run-use`, and displays tasks, workers, and Git worktrees. Before continuing, review branches with pending changes, the actual commits, and the project status. If a Run creation response is lost, use `orca orchestration run-list --environment local --json` to match the objective and its local marker. Use `resume --adopt RUN_ID` only for the matching objective. If a task creation or launch response is lost, check `status`, the inbox, and `worker-show`. Recover the same request using the IDs and instructions Orca returned. Determine whether the first launch took effect before attempting another launch.

## Close a Run

Check each worker's diff and verification evidence, then run `release DISPATCH_ID`. If release is asynchronous, run `status` until it shows `released`. The `finish studio-project/status.md` command checks that all tasks are closed, all terminals are released, and the delivery record is committed to Git. It archives the recovery record locally. The Run remains available in Orca.

For a release, create the Run with `run "Release 0.1.0" --release-candidate`. That Run closes only with `finish studio-project/status.md --release studio-project/releases/0.1.0.json`, which applies `release-check` first and needs both the QA and the adversarial receipts on the candidate. Keep the reviewers' branches until the release is closed, because the gate reads their original commits. Passing the gate does not authorize publication. [Release gate](RELEASE_GATE.md)

## Metrics

`status` queries Orca for the attempt count, time since task creation, status, host, terminal, and outcome. `supervise` measures the attempt's deadline from dispatch. Count failures, blockers, and completed tasks from the actual Run. Record token usage only when the provider supplies a measurement attributable to the task.

## Repeat live verification

Follow the [live acceptance procedure](../.studio/tests/LIVE.md) from an Orca session with a verified provider and a fresh temporary project outside the template. After completing the Run, releasing its workers, and committing the delivery record, run this command from the template checkout with the temporary project path and the actual Run ID.

```sh
python -B .studio/tests/verify_live.py "/path/to/temporary-project" RUN_ID
```

The verifier checks the four completed tasks, their dependencies, the launch settings recorded by Orca, distinct worktrees, released terminals, and tracked deliverables. It also runs the fixture check and confirms that the integration checkout is clean.
