# Bug fix

**Entry criteria**

A bug report records the version, environment, and difference between the expected and observed results. [Bug report template](../templates/bug-report.md)

1. Reproduce the bug with the smallest possible test case and retain logs or a screenshot. If the bug is intermittent, record its frequency, seeds, conditions, and available evidence.
2. Identify the cause, apply the fix, and rerun the case under equivalent conditions. Add an automated regression test if it covers a failure the current suite misses.
3. Check related flows. If the issue depends on packaging or the device, test the affected build. For a finding from a QA or adversarial review, assign a `retest` task. It records the finding with its original ID as `fixed` with the fix revision, or as `resolved` with a reason, together with a passing executed check. Use the `defect` trigger.

**Exit criteria**

Record the revision, whether the bug reproduced before and after the fix, and the verification results. Keep the issue open and assigned if evidence is still missing.

**Handoff**

Send the severity, steps, build, and known debt to QA or the release owner.

**Game jam**

Prioritize startup failures, gameplay blockers, loss of progress, and anything that prevents submission.
