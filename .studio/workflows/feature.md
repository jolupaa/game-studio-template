# Feature

**Entry criteria**

A task describes the expected behavior, dependencies, and observable acceptance criteria. [Task template](../templates/task.md)

1. Identify entry points, data that requires compatibility, and edge cases. Update the GDD feature entry if a rule changes.
2. Implement the feature and integrate it into the player's usual flow. Run the available tests, add coverage for new behavior where appropriate, and check for regressions in related areas.
3. Verify the feature in a build if it affects startup, saves, cooked content, controls, the platform, or distribution. Record evidence for each criterion. If the feature changes a mechanic, an integration, progression, saves, physics, the economy, multiplayer, or the architecture, the director adds an `adversarial` task with the primary risk in its `playtest.trigger` field, separate from QA.

**Exit criteria**

Acceptance criteria verified on the revision and limitations documented.

**Handoff**

Send the affected files or scenes, test instructions, and risks to reviewers and QA.

**Game jam**

Choose a task that completes the gameplay loop and can be verified in the build within minutes.
