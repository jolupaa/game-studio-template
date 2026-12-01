# Release

This workflow is mandatory for every release. The candidate needs independent QA and adversarial reviews, and the release gate must pass before the Run closes. [Release gate](../../docs/RELEASE_GATE.md)

**Entry criteria**

An identified release candidate and beta evidence.

1. Freeze the candidate. Commit the source, build the package, and record its revision, version, platform, configuration, path, and SHA-256. The artifact must be a non-empty regular file inside the project. From here on, commit only under `studio-project/`. Any other change requires a new candidate. Review credits, licenses, materials, and distribution channel requirements.
2. Open the Run with `python .studio/scripts/studio.py run "Release VERSION" --release-candidate`. Create two tasks: one for `qa` and one for `adversarial`, with separate write folders such as `studio-project/reviews/VERSION/qa` and `studio-project/reviews/VERSION/adversarial`. Put the revision, the artifact path and hash, and every earlier blocker ID in both contexts. Also give the artifact's absolute path, because worktrees do not contain ignored build output. Use `adversarial-playtesting` to select the specialty skills and include them in the task context. The adversarial task carries a `playtest` object with `phase`, `trigger` set to `release`, and `candidate`, `artifact`, and `artifact_sha256` equal to the manifest.
3. Each reviewer runs the exact package, writes `report.json` and its executed evidence, delivers one commit, and reports the report path and full commit SHA in `worker_done`. A `fail` verdict still counts as a finished review. [Report template](../templates/adversarial-findings.md)
4. Integrate both deliveries without editing them, and keep the reviewers' branches until the release is closed. Commit the manifest under `studio-project/releases/`, release the workers, and run `python .studio/scripts/studio.py release-check studio-project/releases/VERSION.json`.
5. If the gate fails, follow the corrective loop. Assign fix tasks to the owning roles, build a new candidate, and run fresh QA and adversarial reviews that retest every earlier blocker, within the retry budget. When the budget is exhausted, the director reduces scope, changes approach, or escalates to the owner.
6. Run a smoke test on the exact package in a clean environment. Check any required signature or validation and document what to do if delivery fails. Close the Run with `python .studio/scripts/studio.py finish studio-project/status.md --release studio-project/releases/VERSION.json`.
7. Confirm the delivery destination with the responsible person. Passing the gate does not authorize publication. Publish only when the owner has authorized that channel and version. Retain validation evidence and, where applicable, evidence of the published state.

**Exit criteria**

A package that passed `release-check` and was approved for delivery, with release notes, both review reports, known issues, accepted open findings below `critical` and `blocker`, and a support owner. Once published, verify the artifact through the authorized channel.

**Handoff**

Send the version, artifact hash, manifest, review results, contacts, and rollback or corrective actions to distribution and support.

**Game jam**

Set aside time to package and verify the submission file, controls, credits, and jam requirements. Time-box both reviews and keep the gate. A shorter review that lists what it left `untested` is better than skipping one.
