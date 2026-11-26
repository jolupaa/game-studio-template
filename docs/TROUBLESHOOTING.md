# Troubleshooting

| Symptom | What to check and how to recover |
|---|---|
| Orca is unresponsive | Open the local app. Compare `orca --version` with `orca status --environment local --json`. Use the executable from the active installation. |
| Orca does not recognize the workspace | Open the Git repository root in Orca. Run `orca worktree current --json` from that checkout. Use the agreed main workspace for the director. |
| The setup hook fails | Run `python --version` and `python .studio/scripts/studio.py validate` in the same shell. Check existing project hooks and the interpreter the host uses. |
| Orca rejects the provider or model | Run `doctor` and `orca agent installed --environment local --json`. Check that the model appears in that provider's catalog, then run `validate --online`. |
| Claude Code is missing or not signed in | Run `claude --version` and `claude auth status --json` in the worker's environment. Sign in with `claude auth login` using your claude.ai subscription, and expect `authMethod` `claude.ai` and `apiProvider` `firstParty`. Remove API key or alternate endpoint variables. |
| `opus` or `sonnet` is not in the Claude Code catalog | Update Claude Code and check your subscription, then run `doctor` again. It reads the `initialize` control catalog without a generation. |
| Claude Code is unavailable or over its usage limit | Wait, or apply the role's Codex fallback by hand in `.studio/local/team.yaml` and run `validate --online`. See [Local overrides](CUSTOMIZATION.md#local-overrides). |
| A worker requests permission | Inspect the action and its scope. The director asks the owner only for the approval the action requires. Keep the task blocked until the owner grants any missing permissions. |
| A dependency or reserved path blocks a task | Review the dependency graph and path reservations. Wait for the upstream deliverable, verify its diff, and integrate its commit before dispatching the dependent task. |
| A receipt is missing | Check the actual Run, Task, and Dispatch records and any returned request IDs. Resume the Run before deciding whether to retry. |
| A worker disconnects | Inspect `worker-show`, the worktree, and the latest commit. If you cannot tell whether the worker is still active, reconcile its state before starting a replacement. |
| An update reports a conflict | Keep both the project and template versions. Review the preview and resolve the affected files as described in the [update guide](UPDATING.md). |
| An engine is missing or the version differs | Use `integrations --help` and check the executable and the project's engine version. Engine tests require the tools and licenses on that host. |

If schema validation fails, run `validate` first and compare your customizations with the documented examples. Unknown providers and keys are rejected, so remove outdated entries from `.studio/local/`. Git stores the infrastructure and the project records. The Orca instance and ignored local files hold execution state. A Git copy alone cannot recover running processes.
