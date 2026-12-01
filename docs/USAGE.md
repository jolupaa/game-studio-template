# Daily use

Open the game's repository root in Orca. If you just created the repository, follow the [installation guide](INSTALLATION.md) first. Then run these commands.

```sh
python .studio/scripts/studio.py doctor
python .studio/scripts/studio.py validate --online
python .studio/scripts/studio.py start
```

For a final release, ask the director to open a release-candidate Run. QA verifies the player requirements and the adversarial specialist independently challenges the same playable build. Both reviewers return evidence before the director closes the release. [Release workflow](../.studio/workflows/release.md)

Describe the game to the director. Include the experience you want to create, the intended audience, the target platforms, and the limits of the first milestone. The director reads the brief and identifies decisions that need your input. For an existing game, the director reviews the current branch, engine, assets, and tests before proposing changes. Reuse your director chat if you already have one. `start --prompt-only` prints instructions for an open session.

| Owner's action | Director's responsibilities |
|---|---|
| Agree on a vision and initial scope | Record the brief, hypotheses, and ways to validate them |
| Request a prototype | Choose a workflow and test the mechanic early with placeholder assets |
| Approve the vertical slice | Plan deliverables with dependencies, builds, and separate review |
| Review a deliverable | Present the commit, reproducible evidence, risks, and outstanding costs |
| Return after a restart | Run `resume`, read the project status, and reconcile the worktrees with Orca |

Use the [workflows](../.studio/workflows/) and [templates](../.studio/templates/) as needed. Keep a short status update, build references, decisions, and open defects in `studio-project/`. Expand the GDD, architecture documentation, art bible, backlog, and history as the project needs them. For a short prototype, a hypothesis, a build, and observations are enough.

Joint design and programming prototypes with placeholder models follow the approach described by Team Asobi. Using player observations to set priorities draws on Supergiant's documented experience developing Hades. [Official Team Asobi interview](https://blog.playstation.com/2024/09/09/astro-bot-how-team-asobi-created-a-unified-vision-for-fun/) · [Supergiant on Hades](https://www.supergiantgames.com/blog/hades-now-out-of-early-access/)
