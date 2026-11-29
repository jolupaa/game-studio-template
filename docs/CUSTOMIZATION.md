# Customize the studio

The defaults are in `.studio/team.yaml` and `.studio/settings.yaml`. Use `.studio/local/team.yaml` and `.studio/local/settings.yaml` for machine-specific preferences. All four files use UTF-8 and YAML 1.2 with strict JSON syntax. Use double quotes for keys and strings, and avoid comments, trailing commas, and duplicate keys. The loader merges objects by key and replaces lists in full.

## Team

| Role | Role title | Effective provider and model | Effort | Manual Codex fallback |
| --- | --- | --- | --- | --- |
| `director` | Game Director & Executive Producer | `codex/gpt-6.2-astra` | `high` | None |
| `designer` | Game Designer | `claude/opus` | `medium` | `gpt-6.2-astra`, `medium` |
| `developer` | Technical Director & Gameplay Developer | `claude/sonnet` | `medium` | `gpt-6.2-sol`, `medium` |
| `artist` | Art & Content Director | `claude/sonnet` | `medium` | `gpt-6.2-sol`, `medium` |
| `qa` | QA Engineer & Playtester | `codex/gpt-6.2-sol` | `medium` | None |
| `adversarial` | Adversarial Playtester | `codex/gpt-6.2-astra` | `high` | None |

`claude` is the Orca provider ID for Claude Code. `opus` and `sonnet` are Claude Code model aliases, listed as Opus 5.5 and Sonnet 5.5 when checked with Claude Code 2.1.332. The model an alias resolves to can change with Claude Code releases and by account.

Each role keeps its name and its instruction file at `.studio/agents/{role}.md`. The director occupies one coordinator instance. The other roles start on demand. The adversarial playtester runs at most one instance at a time and works independently of QA. [Adversarial testing](ADVERSARIAL_SKILLS.md) The default shared limit is three additional workers. Each role also has its own instance limit, responsibilities, permissions, tools, and restrictions. These settings guide the coordinator. Runtime access depends on Orca and the provider.

The effective settings are `provider`, `model`, and `effort`. The `preferred.label` field is the display name of the preference. The `fallback` field records a Codex target for the roles that use Claude Code. The new settings are validated before launch.

## Local overrides

Put machine-specific changes in `.studio/local/team.yaml`. Include only the roles and keys you want to change. Git ignores this directory. For example, this raises the developer's reasoning effort.

```json
{
  "developer": {"effort": "high"}
}
```

The fallback is manual. If Claude Code is unavailable or its subscription limit is reached, the studio does not switch providers on its own. Copy the role's fallback into its effective settings, changing `provider`, `model`, and `effort` together.

```json
{
  "designer": {"provider": "codex", "model": "gpt-6.2-astra", "effort": "medium"}
}
```

Run `python .studio/scripts/studio.py validate --online` after any change. Remove the override to return to the defaults.

Model choices belong to the role. A task contract has no `provider`, `model`, or `effort` field and cannot override them; every task for a role launches with that role's effective settings. To run the adversarial playtester on Claude Code instead, change the role:

```json
{
  "adversarial": {"provider": "claude", "model": "opus", "effort": "high"}
}
```

Keep QA and the adversarial playtester on separate sessions even when they share a provider; the release gate checks that their tasks, dispatches, workers, and evidence are distinct.

## Role skills

Run `python .studio/scripts/studio.py validate` to list the skill IDs assigned to each role under `role_skills`. The director receives its list on startup. Each specialist receives its list in the Orca task contract. The skills are discoverable by both clients in the project, so a role can keep its specializations when you switch its provider.

To change the selection for one agent, edit `.studio/local/team.yaml`. A `skills` list replaces that role's entire default list. The `adversarial` role receives the 12 adversarial pack skills plus the bundled engine, save, physics, multiplayer, input, data, and genre skills they name, listed as `REUSED_BY_ADVERSARIAL` in `.studio/scripts/engine_skills.py`. Those shared skills keep their primary role. This example gives QA the Godot headless testing and export skills.

```json
{
  "qa": {"skills": ["godot-gdscript-headless-testing", "godot-export"]}
}
```

You can also name an additional skill installed in the assigned provider. Use the `name` from the skill's `SKILL.md`. A role assignment selects instructions for the agent. Orca and the editor control the permissions of its tools. [Engine installation](ENGINE_TOOLS.md)

## Native authentication

Each provider uses the sign-in stored by its own CLI on the machine that runs the worker. Do not put credentials or tokens in studio files.

- **Codex.** Run `codex login` and check with `codex login status`, which must report ChatGPT authentication. Environment variables for API keys or alternate endpoints prevent that check from passing.
- **Claude Code.** Run `claude auth login` and check with `claude auth status --json`. A claude.ai subscription sign-in reports `loggedIn: true`, `authMethod: "claude.ai"`, and `apiProvider: "firstParty"`. API keys, alternate endpoints, and third-party cloud providers can change how usage is billed, so remove those variables from the worker's environment.

`doctor` reads Claude Code's model catalog from the `models` list in the response to its `initialize` control request. This probe sends no prompt and runs no generation. It shows which aliases the installed CLI offers, but not how much subscription quota remains. Run `orca agent installed --json` to check that Orca lists `claude` and `codex`.

## Settings

- `max_workers` sets the total number of workers in addition to the director. It defaults to three. Adjust it and a role's `max_instances` when the project needs a different level of concurrency. `max_retries` specifies the number of retries after the initial attempt. `retry_backoff_seconds` specifies the wait in seconds, and `task_timeout_minutes` sets the deadline in minutes.
- `git.worker_commits` authorizes local commits by workers with the corresponding role permission. `review` configures director review and the QA step before release. `release-check` and `finish --release` always require both a QA review and an adversarial review of the candidate, whatever these settings say. [Release gate](RELEASE_GATE.md)
- `integrations.orca` and `integrations.github` specify which integrations are enabled. External and destructive actions still require approval. Policy disables `git.auto_push`, the publishing permission for every role, and additional spending.
- `memory.enabled` enables local project records. `memory.scope` accepts `studio` and `project`. `autonomy` accepts `supervised` and `delegated`, with `supervised` as the default.
- `production.engine` accepts an engine name or `null` if the choice is pending. `production.target_platforms` lists preferred platforms and starts empty. `production.asset_policy` accepts `original_only` and `original_or_licensed`. These preferences inform the production brief.
- `playtest_budget` limits each `gameplay-replay` run with five positive integers: `max_cases` (20 cases per trace), `max_actions` (200 actions per case), `wall_seconds` (60 seconds for all cases together, also the CPU limit per process), `memory_mib` (512 MiB of address space per process), and `output_kib` (256 KiB of output for all cases together). Too many cases or actions refuse the trace; running out of time or output stops the current case and marks the rest `not_run`. Raise a value in `.studio/local/settings.yaml` only for a larger, trusted local game. [Gameplay replay](GAMEPLAY_REPLAY.md)

```json
{
  "playtest_budget": {"max_cases": 20, "max_actions": 200, "wall_seconds": 60, "memory_mib": 512, "output_kib": 256}
}
```

- `state_dir` points to `.studio/state` and `project_dir` to `studio-project`. The template fixes these relative paths. The configuration, its instruction files, and both paths must be within the repository root and free of symbolic links.

## Python interface

The `.studio/scripts/configuration.py` module uses the Python 3.10 or later standard library.

- `load_config(root: Path) -> tuple[dict, dict]` validates the defaults and applies local preferences. It returns `(team, settings)`, with `team` keyed by role. `instructions` is a path relative to `root`. A schema, policy, or path error raises `ConfigError`, a subclass of `ValueError`. The loader works without provider access.
- `doctor(root: Path) -> dict` returns a JSON-serializable report. It includes the Orca version, runtime reachability, and installed studio providers, the authentication status of Codex, Claude, and GitHub, the available Codex and Claude Code catalogs, and which tools are present. For Claude Code it uses the `initialize` control request described above, without a generation. It queries `model/list` over stdio if Codex is authenticated through ChatGPT and falls back to the IDs and effort levels in `models_cache.json` if the local server returns no catalog. Queries have time limits and the report includes only selected data, excluding credentials, account paths, and raw output.
- `validate_launch(root: Path, provider: str, model: str, effort: str | None) -> dict` checks Orca, the agent, the provider's catalog, and its native authentication. The `provider` is `codex` or `claude`. It returns `provider`, `model`, `effort`, `auth`, and `catalog_source`, or raises `ConfigError`. The coordinator can use this result to build the Orca arguments and omit `--effort` when the value is `None`. The check queries status and catalogs without generating content.

Run the isolated tests from the repository root.

```sh
python -B -m unittest discover -s .studio/tests -p test_configuration.py
```
