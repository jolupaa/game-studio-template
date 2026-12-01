# Update the studio

Use a trusted template checkout with the desired version at `HEAD`. Run the command from that checkout and use the game repository root as the destination.

```sh
python3 -B .studio/scripts/studio.py update "/path/my game"
python3 -B .studio/scripts/studio.py update "/path/my game" --apply
```

The command reads the distribution from the commit at `HEAD`. The distribution includes the root files defined by the template and the eligible files in `.studio/` and `docs/`. Local state, caches, and uncommitted edits are excluded. The template's `VERSION` file uses numeric `X.Y.Z` format. The updater rejects versions older than the one recorded in the manifest.

Version 2.1 adds project skills and MCP configuration for Claude Code and Codex. The update preview shows the files and engine packages it will install. Apply with `--skip-downloads` if runtime downloads should wait, then run `python .studio/scripts/studio.py setup` in the game repository to finish. [Engine tools](ENGINE_TOOLS.md)

Version 2.2 adds the `adversarial` role, its 12 skills, the release gate, and gameplay replay. See [Upgrading to 2.2](#upgrading-to-22).

## Managed files and conflicts

The updater compares the SHA-256 hashes in the game's manifest with the current files and the incoming version. It updates or removes a file when its contents still match the installed version. If the template leaves the file unchanged, the updater keeps local edits. It can also accept a file that already matches the incoming version.

The updater preserves `studio-project/`, local state, and the game's root files. It may add rules to `.gitignore` to exclude local state. Check `.studio/managed.json` for the installed studio version. The root `VERSION` file may belong to the game itself.

When the project and template make conflicting changes to a managed file, the command shows the conflict and stops before applying the plan. Save your customization outside the conflicting path. If the template still includes the file, put an exact copy of either the base version or the incoming version at that path. If the template removes the file, save your copy under another name and remove the old path. Run the preview again, then apply the update. Reapply any relevant customizations and review `git diff` and `git status` before committing.

## Recover from an interrupted operation

The updater writes each file by replacement and writes the manifest last. If a write fails, it attempts to restore files it has already changed. An abrupt interruption such as a power outage can leave partial changes and the `.studio/lifecycle-pending` directory. The command blocks new operations while that directory exists.

Confirm the previous process has ended. Back up the working tree, review `git status`, and use your commit or backup to restore the affected files and manifest to their previous state. Once you have restored that state, remove `.studio/lifecycle-pending` and rerun the preview. Recovery from an abrupt interruption is manual.

## Upgrading from 1.0 to 2.0

The supported provider IDs are `claude` and `codex`. From the new template checkout, preview and apply the update as described above. The updater preserves project-owned root files and local overrides.

Sign in with `claude auth login`. Projects that used the factory configuration can then run `python .studio/scripts/studio.py validate --online` to check the new team.

Projects with local overrides need three additional steps.

1. Review `.studio/local/team.yaml`. To adopt the new defaults, remove the `provider`, `model`, and `effort` overrides for `designer`, `developer`, and `artist`. Also remove any `preferred` or `fallback` override that names a retired provider. Keep other preferences. For custom routes, see the [configuration examples](CUSTOMIZATION.md#local-overrides).
2. In `.studio/local/settings.yaml`, remove the old manual subscription attestation from the `approval` object. Claude Code now reports its subscription directly.
3. Run `python .studio/scripts/studio.py validate --online` from the game repository. Check that the reported provider and model match your choices for each role.

The updater preserves project-owned README files. Review any role descriptions you copied into your game's README.

## Upgrading to 2.2

Preview and apply the update as described above. The update installs `.studio/agents/adversarial.md`, the 12 adversarial skills for both clients, and the default `playtest_budget` settings. It keeps skills that already exist in the project under the same ID. If the project already has a skill called `property-based-testing` or `mutation-testing`, that skill stays in place and the studio's copy is not installed.

In 2.2.1 the default director, design, development, art and QA assignments include selected adversarial skills. A local `skills` list replaces the defaults for that role. Compare it with the IDs shown by `validate` before deciding which methods to add. The update refreshes the bundled sources under `.studio/integrations/skill-packs/adversarial/skills/` and keeps existing client skill folders. To adopt a refreshed copy, move the corresponding client skill folder to a backup outside the skills directory, then run `python .studio/scripts/studio.py setup --skip-downloads` in the game. Compare any customizations before restoring them.

1. If `.studio/local/team.yaml` assigns roles to one provider only, add `adversarial` with the same provider, model, and effort. For example, `{"adversarial": {"provider": "claude", "model": "opus", "effort": "high"}}`.
2. Run `python .studio/scripts/studio.py validate --online` and check that it reports six roles and lists the adversarial skills under `role_skills`.
3. For the next release, create the Run with `run OBJECTIVE --release-candidate` and follow the [release gate](RELEASE_GATE.md). Runs created before 2.2 close with ordinary `finish`.
4. `gameplay-replay` needs Linux with bubblewrap and prlimit. Other hosts exit with status 3 and the reason. The rest of the studio works without them. [Gameplay replay](GAMEPLAY_REPLAY.md)
