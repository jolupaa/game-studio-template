# Customize the studio

The defaults are in `.studio/team.yaml` and `.studio/settings.yaml`. Use `.studio/local/team.yaml` and `.studio/local/settings.yaml` for machine-specific preferences. All four files use UTF-8 and YAML 1.2 with strict JSON syntax. Use double quotes for keys and strings, and avoid comments, trailing commas, and duplicate keys. The loader merges objects by key and replaces lists in full.

## Team

| Role | Role title | Effective provider and model | Effort | Preference |
| --- | --- | --- | --- | --- |
| `director` | Game Director & Executive Producer | `codex/gpt-6.2-astra` | `high` | Codex GPT-6.2 Astra |
| `designer` | Game Designer | `codex/gpt-6.2-astra` | `medium` | Antigravity Claude Opus 5.5 |
| `developer` | Technical Director & Gameplay Developer | `codex/gpt-6.2-sol` | `medium` | Antigravity Claude Sonnet 5.5 |
| `artist` | Art & Content Director | `codex/gpt-6.2-sol` | `medium` | Antigravity Gemini 4 Carbon |
| `qa` | QA Engineer & Playtester | `codex/gpt-6.2-sol` | `medium` | Codex GPT-6.2 Sol |

Each role keeps its name and its instruction file at `.studio/agents/{role}.md`. The director occupies one coordinator instance. The other roles start on demand. The default shared limit is three additional workers. Each role also has its own instance limit, responsibilities, permissions, tools, and restrictions. These settings guide the coordinator. Runtime access depends on Orca and the provider.

The effective settings are `provider`, `model`, and `effort`. The `preferred.label` field is the display name of the preference. The `fallback` field records the Codex fallback for roles that prefer Antigravity. To switch providers, edit the effective settings. The new settings are validated before launch.

To increase the developer's reasoning effort, save this example in `.studio/local/team.yaml`.

```json
{
  "developer": {"effort": "high"}
}
```

## Antigravity

Run `orca agent installed --json` and `agy models` on the machine that will run the worker. Use the exact ID returned by `agy models`. The example below configures the art role with a model ID that appeared in the local catalog during verification. Check that it is available in your catalog before using it.

```json
{
  "artist": {
    "provider": "antigravity",
    "model": "gemini-4-hydrogen-medium",
    "effort": null
  }
}
```

Setting effort to `null` uses the model's default. Set an explicit effort only if `agy --help` lists it as a valid option. The catalog can vary by account or installation.

Confirm that Antigravity uses an authorized subscription and that the selected model is covered at no extra cost. Record that confirmation in `.studio/local/settings.yaml`.

```json
{
  "approval": {"antigravity_subscription_attested": true}
}
```

Attestation is local and manual because the Antigravity CLI examined during verification does not report billing status. Revoke it when you switch accounts or can no longer confirm coverage. Codex requires `codex login status` to report ChatGPT authentication. Environment variables for API keys or alternate endpoints prevent that check from passing.

## Settings

- `max_workers` sets the total number of workers in addition to the director. It defaults to three. Adjust it and a role's `max_instances` when the project needs a different level of concurrency. `max_retries` specifies the number of retries after the initial attempt. `retry_backoff_seconds` specifies the wait in seconds, and `task_timeout_minutes` sets the deadline in minutes.
- `git.worker_commits` authorizes local commits by workers with the corresponding role permission. `review` configures director review and the QA step before release.
- `integrations.orca` and `integrations.github` specify which integrations are enabled. External and destructive actions still require approval. Policy disables `git.auto_push`, the publishing permission for every role, and additional spending.
- `memory.enabled` enables local project records. `memory.scope` accepts `studio` and `project`. `autonomy` accepts `supervised` and `delegated`, with `supervised` as the default.
- `production.engine` accepts an engine name or `null` if the choice is pending. `production.target_platforms` lists preferred platforms and starts empty. `production.asset_policy` accepts `original_only` and `original_or_licensed`. These preferences inform the production brief.
- `state_dir` points to `.studio/state` and `project_dir` to `studio-project`. The template fixes these relative paths. The configuration, its instruction files, and both paths must be within the repository root and free of symbolic links.

## Python interface

The `.studio/scripts/configuration.py` module uses the Python 3.10 or later standard library.

- `load_config(root: Path) -> tuple[dict, dict]` validates the defaults and applies local preferences. It returns `(team, settings)`, with `team` keyed by role. `instructions` is a path relative to `root`. A schema, policy, or path error raises `ConfigError`, a subclass of `ValueError`. The loader works without provider access.
- `doctor(root: Path) -> dict` returns a JSON-serializable report. It includes the Orca version, scope, and installed agents, the authentication status of Codex, Claude, and GitHub, the available Codex and Antigravity catalogs, and which tools are present. It queries `model/list` over stdio if Codex is authenticated through ChatGPT and falls back to the IDs and effort levels in `models_cache.json` if the local server returns no catalog. Queries have time limits and the report includes only selected data, excluding credentials, account paths, and raw output.
- `validate_launch(root: Path, provider: str, model: str, effort: str | None) -> dict` checks Orca, the agent, the catalog, and the relevant authentication or attestation. It returns `provider`, `model`, `effort`, `auth`, and `catalog_source`, or raises `ConfigError`. The coordinator can use this result to build the Orca arguments and omit `--effort` when the value is `None`. The check queries status and catalogs without generating content.

Run the isolated tests from the repository root.

```sh
python -B -m unittest discover -s .studio/tests -p test_configuration.py
```
