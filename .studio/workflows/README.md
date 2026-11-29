# Production workflows

Use the workflow that fits the decision or deliverable at hand. Record decisions, scope, and evidence in `studio-project/`, with links to the code and artifacts for the revision. For an existing project, keep its established locations and link to them from the project record.

| Work | Workflow |
| --- | --- |
| Start or onboard a project | [New project](new-project.md) · [Existing project](existing-project.md) |
| Define the game and address its risks | [Concept](concept.md) · [Prototype](prototype.md) · [Preproduction](preproduction.md) |
| Validate the production process | [Vertical slice](vertical-slice.md) |
| Change and verify the game | [Feature](feature.md) · [Bug fix](bug-fix.md) · [Optimization](optimization.md) · [Playtesting](playtesting.md) |
| Prepare a release | [Alpha](alpha.md) · [Beta](beta.md) · [Release](release.md) (mandatory gate) |

Risky changes also get an independent adversarial review, and every release passes the [release gate](../../docs/RELEASE_GATE.md) with QA and adversarial evidence. [Adversarial role](../agents/adversarial.md) · [Adversarial skills](../../docs/ADVERSARIAL_SKILLS.md)

Each handoff records the revision, the result, the tests run, any blockers, and the recipient. For each build, record the engine, platform, configuration, command or editor action, artifact path, and revision. Verify the artifact in the target environment. Use the integrations inventory to find tools and prepare commands. [Handoff template](../templates/handoff.md) · [Integrations inventory](../integrations/tools/README.md)

For a game jam, combine phases and time-box each one. Use a brief, a cut list, a playable loop, and a build that a second player can launch. Keep the criteria that determine whether the game is playable and can be submitted on time, and leave a buffer based on the jam rules.
