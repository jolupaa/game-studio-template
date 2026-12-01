# Game Studio for Orca

This template lets you run game development projects from a single chat. The **Game Director & Executive Producer** agrees on the goal with you and delegates design, programming, art, QA, and adversarial testing to specialists as needed. Orca runs the work and tracks tasks, dependencies, messages, and workers. Git records each game's deliverables and project history.

## Start your first project

You need Git, Python 3.10 or later, and the Orca app and CLI. The default team uses only Codex through ChatGPT and Claude Code through claude.ai. You can also assign all six roles to either provider and sign in only to that one. Use `python3` or `py -3` if that is the interpreter command on your machine. The hook in `orca.yaml` uses `python`.

Run these commands from the template checkout.

```sh
python .studio/scripts/studio.py init ../my-game
python .studio/scripts/studio.py init ../my-game --apply
```

Review and commit the installation from the new repository. If you used **Use this template** on GitHub and are already in a clone of your new game repository, run `init . --apply` there.

Open the game repository as a project in Orca. Run `python .studio/scripts/studio.py setup --skip-downloads` there to install Orca's bundled coordination skills. Choose your team's models as described below or keep the defaults. Run `python .studio/scripts/studio.py validate --online`, then `python .studio/scripts/studio.py start`. Describe the game to the director.

## Install in an existing project or update the studio

Run these commands from the version of the template you want to use.

```sh
python .studio/scripts/studio.py install ../existing-game
python .studio/scripts/studio.py install ../existing-game --apply
python .studio/scripts/studio.py update ../existing-game
python .studio/scripts/studio.py update ../existing-game --apply
```

Each operation previews its plan and checks for conflicts. The manifest records the installed version and the files the template manages. Existing instructions and Orca configuration belong to the project. Review both when you add the studio. [Installation](docs/INSTALLATION.md) · [Updating](docs/UPDATING.md)

### Engine tools and agent skills

`init --apply`, `install --apply`, and `update --apply` install engine skills for both clients and register all four MCP servers in the game repository. Claude Code reads `.claude/skills/` and `.mcp.json`. Codex reads `.agents/skills/` and `.codex/config.toml`. Commit the generated project files so Orca's worker worktrees inherit them.

| Engine | What the installer prepares |
|---|---|
| Blender | The `mcp-for-blender` server and its matching add-on. Add `--blender-user-addon` to install the add-on in your Blender profile, then enable it in Blender. |
| Unity | MCP for Unity by CoplayDev. In a Unity project, the installer adds the editor package to the project manifest. Start its HTTP server from Unity. |
| Unreal Engine | Epic's native Model Context Protocol server. In a compatible project the installer enables the engine plugins. Start the server in Unreal Editor. |
| Godot | Coding-Solo's local MCP server and Godot 4 skills for GDScript, scenes, shaders and headless testing. The MCP is community-maintained. Install Godot to run engine tools. |

Install Node.js with npm and the `uv` toolchain (including `uvx`) for runtime downloads. For an offline installation, add `--skip-downloads` to the command. The bundled skills, client configuration, and applicable editor project files are installed offline. Run `python .studio/scripts/studio.py setup` in the game checkout when you are ready to fetch the runtimes. [Engine requirements and activation](docs/ENGINE_TOOLS.md)

Each role’s launch prompt lists its assigned skills. For a high-risk change or release, the director uses `adversarial-playtesting` to brief the independent specialist. Design contributes progression and economy rules, development uses property and save checks for regressions, and art supplies collision cases. QA verifies the intended player experience in its own session. Run `python .studio/scripts/studio.py validate` to see the effective IDs under `role_skills`. [Customize a role’s skills](docs/CUSTOMIZATION.md#role-skills)

The template bundles 77 skills: the game development collection, Epic's Unreal skills, CoplayDev's Unity operator guide, the Blender `create-3d-model` pack, and 12 studio-authored adversarial testing skills. [Adversarial skills](docs/ADVERSARIAL_SKILLS.md) It also recognizes the Blender Developer Tools skills and `unreal-5-9` when they are already installed for that agent's provider. [Pack versions and licenses](.studio/integrations/skill-packs/README.md)

## Default team

| Role | Configuration key | Provider (Orca ID) | Model | Effort |
|---|---|---|---|---|
| Direction and production | `director` | Codex (`codex`) | `gpt-6.2-astra` | `high` |
| Design | `designer` | Claude Code (`claude`) | `opus` (Opus 5.5) | `medium` |
| Technical direction and gameplay | `developer` | Claude Code (`claude`) | `sonnet` (Sonnet 5.5) | `medium` |
| Art direction and content | `artist` | Claude Code (`claude`) | `sonnet` (Sonnet 5.5) | `medium` |
| QA and playtesting | `qa` | Codex (`codex`) | `gpt-6.2-sol` | `medium` |
| Adversarial playtesting | `adversarial` | Codex (`codex`) | `gpt-6.2-astra` | `high` |

The adversarial playtester starts on demand, runs one instance at a time and has no fallback. It works separately from QA and tries to break the game through normal play: exploits, softlocks, physics, saves, economy, stress and fault cases, and defensive authority checks for multiplayer. The director assigns it when a change touches a risk area and always for a release candidate. [Adversarial testing](docs/ADVERSARIAL_SKILLS.md) · [Release gate](docs/RELEASE_GATE.md)

For a temporary specialty, the director adds an identity, responsibility, and completion condition to the task. Each instance counts toward the shared limit of three workers. [Delegation](.studio/protocols/delegation.md)

## Change the model for each agent

1. From the game repository, run `python .studio/scripts/studio.py doctor`. Look under `codex.models` or `claude.models` for a model ID or alias and the reasoning effort levels it supports. Choose a model included in your subscription.
2. Create the `.studio/local/` folder if needed, then edit `team.yaml` inside it (create the file if needed). Use **strict JSON** with double quotes. Only include the roles you want to change. Git ignores this file, so the choices stay local to this checkout.
3. Run `python .studio/scripts/studio.py validate --online`. It prints the effective provider, model, and effort for all six roles and checks them against your signed-in providers. The new choices apply the next time the director or a worker starts.

This example for `.studio/local/team.yaml` moves design to Codex and uses Opus for programming.

```json
{
  "designer": {"provider": "codex", "model": "gpt-6.2-astra", "effort": "medium"},
  "developer": {"provider": "claude", "model": "opus", "effort": "high"}
}
```

Use the same format for `director`, `artist`, `qa`, or `adversarial`. Model choices belong to a role, not to a task: a task contract cannot override them. When switching providers, set `provider`, `model`, and `effort` together. Omitted roles inherit the defaults above. To restore one agent's default, remove its entry and validate again. Switching to a fallback is also a manual change in this file. [More configuration examples](docs/CUSTOMIZATION.md#local-overrides)

## Repository layout and commands

| Path | Purpose |
|---|---|
| `orca.yaml` | Native Orca configuration for setup and the initial tab |
| `.studio/team.yaml`, `.studio/settings.yaml` | Studio configuration read by the Python CLI |
| `.studio/agents/`, `.studio/protocols/` | Instructions for six roles and operating protocols |
| `.studio/workflows/`, `.studio/templates/` | Production phases and deliverable formats |
| `.studio/integrations/`, `.studio/scripts/`, `.studio/tests/` | Adapters, command-line interface, and tests |
| `docs/`, `VERSION`, `CHANGELOG.md`, `AGENTS.md` | Guides, release history, and entry point for agents |
| `studio-project/` | Project records created for each game |
| `.studio/local/`, `.studio/state/` | Checkout-specific preferences and recovery state |

`python .studio/scripts/studio.py --help` lists the available commands. `test` runs the isolated tests. `integrations detect` inventories tools and project markers. `resume` recovers the director's Run and displays the current Orca and Git state.

Releases go through a gate that needs independent evidence from QA and from the adversarial playtester on the same exact build:

```sh
python .studio/scripts/studio.py run "Release 0.1.0" --release-candidate
python .studio/scripts/studio.py release-check studio-project/releases/0.1.0.json
python .studio/scripts/studio.py finish studio-project/status.md --release studio-project/releases/0.1.0.json
```

`gameplay-replay GAME TRACE` replays recorded player commands against a Python game inside a confined process, within the `playtest_budget` settings, and prints JSON evidence. Passing the gate does not authorize publication; the owner still approves it.

[Daily use](docs/USAGE.md) · [Orchestration and recovery](docs/ORCHESTRATION.md) · [Release gate](docs/RELEASE_GATE.md) · [Gameplay replay](docs/GAMEPLAY_REPLAY.md) · [Playtest benchmark](docs/GAMEPLAY_BENCHMARK.md) · [Troubleshooting](docs/TROUBLESHOOTING.md) · [Release verification](docs/VERIFICATION.md)

## GitHub template repository

Choose **Use this template → Create a new repository** on GitHub. Clone your new repository and follow the first-project instructions above. Each generated repository has its own history. Use the studio's `update` command to bring later template changes into an existing game. [Create a repository from this template](https://github.com/jolupaa/game-studio-template/generate)
