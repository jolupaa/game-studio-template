# Game Studio for Orca

This template lets you run game development projects from a single chat. The **Game Director & Executive Producer** agrees on the goal with you and delegates design, programming, art, and QA to specialists as needed. Orca runs the work and tracks tasks, dependencies, messages, and workers. Git records each game's deliverables and project history.

## Start your first project

You need Git, Python 3.10 or later, the Orca app and CLI, Codex signed in with ChatGPT, and Claude Code signed in with a claude.ai subscription. Both subscriptions must cover the configured models. Use `python3` or `py -3` if that is the interpreter command on your machine. The hook in `orca.yaml` uses `python`.

Run these commands from the template checkout.

```sh
python .studio/scripts/studio.py setup
python .studio/scripts/studio.py validate --online
python .studio/scripts/studio.py init ../my-game
python .studio/scripts/studio.py init ../my-game --apply
```

Review and commit the installation from the new repository. Open it as a project in Orca, run `python .studio/scripts/studio.py start` there, and describe the game to the director. If you used **Use this template** on GitHub and are already in a clone of your new game repository, run `init . --apply` there.

## Install in an existing project or update the studio

Run these commands from the version of the template you want to use.

```sh
python .studio/scripts/studio.py install ../existing-game
python .studio/scripts/studio.py install ../existing-game --apply
python .studio/scripts/studio.py update ../existing-game
python .studio/scripts/studio.py update ../existing-game --apply
```

Each operation previews its plan and checks for conflicts. The manifest records the installed version and the files the template manages. Existing instructions and Orca configuration belong to the project. Review both when you add the studio. [Installation](docs/INSTALLATION.md) · [Updating](docs/UPDATING.md)

## Default team

| Role | Provider (Orca ID) | Model | Effort |
|---|---|---|---|
| Direction and production | Codex (`codex`) | `gpt-6.2-astra` | `high` |
| Design | Claude Code (`claude`) | `opus` (Opus 5.5) | `medium` |
| Technical direction and gameplay | Claude Code (`claude`) | `sonnet` (Sonnet 5.5) | `medium` |
| Art direction and content | Claude Code (`claude`) | `sonnet` (Sonnet 5.5) | `medium` |
| QA and playtesting | Codex (`codex`) | `gpt-6.2-sol` | `medium` |

Each provider uses its own native sign-in. Check your account's model catalogs with `doctor`. To change a model, edit `.studio/local/team.yaml` and run `validate --online`. The design, development, and art roles record a Codex fallback that you apply manually in the same file. The studio does not switch providers on its own. For a temporary specialty, the director adds an identity, responsibility, and completion condition to the task. Each instance counts toward the shared limit of three workers. [Customization](docs/CUSTOMIZATION.md) · [Delegation](.studio/protocols/delegation.md)

## Repository layout and commands

| Path | Purpose |
|---|---|
| `orca.yaml` | Native Orca configuration for setup and the initial tab |
| `.studio/team.yaml`, `.studio/settings.yaml` | Studio configuration read by the Python CLI |
| `.studio/agents/`, `.studio/protocols/` | Instructions for five roles and operating protocols |
| `.studio/workflows/`, `.studio/templates/` | Production phases and deliverable formats |
| `.studio/integrations/`, `.studio/scripts/`, `.studio/tests/` | Adapters, command-line interface, and tests |
| `docs/`, `VERSION`, `CHANGELOG.md`, `AGENTS.md` | Guides, release history, and entry point for agents |
| `studio-project/` | Project records created for each game |
| `.studio/local/`, `.studio/state/` | Checkout-specific preferences and recovery state |

`python .studio/scripts/studio.py --help` lists the available commands. `test` runs the isolated tests. `integrations detect` inventories tools and project markers. `resume` recovers the director's Run and displays the current Orca and Git state.

[Daily use](docs/USAGE.md) · [Orchestration and recovery](docs/ORCHESTRATION.md) · [Troubleshooting](docs/TROUBLESHOOTING.md) · [Release verification](docs/VERIFICATION.md)

## GitHub template repository

Choose **Use this template → Create a new repository** on GitHub. Clone your new repository and follow the first-project instructions above. Each generated repository has its own history. Use the studio's `update` command to bring later template changes into an existing game. [Create a repository from this template](https://github.com/jolupaa/game-studio-template/generate)
