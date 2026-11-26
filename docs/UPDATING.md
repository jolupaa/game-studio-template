# Update the studio

Use a trusted template checkout with the desired version at `HEAD`. Run the command from that checkout and use the game repository root as the destination.

```sh
python3 -B .studio/scripts/studio.py update "/path/my game"
python3 -B .studio/scripts/studio.py update "/path/my game" --apply
```

The command reads the distribution from the commit at `HEAD`. The distribution includes the root files defined by the template and the eligible files in `.studio/` and `docs/`. Local state, caches, and uncommitted edits are excluded. The template's `VERSION` file uses numeric `X.Y.Z` format. The updater rejects versions older than the one recorded in the manifest.

## Managed files and conflicts

The updater compares the SHA-256 hashes in the game's manifest with the current files and the incoming version. It updates or removes a file when its contents still match the installed version. If the template leaves the file unchanged, the updater keeps local edits. It can also accept a file that already matches the incoming version.

The updater preserves `studio-project/`, local state, and the game's root files. It may add rules to `.gitignore` to exclude local state. Check `.studio/managed.json` for the installed studio version. The root `VERSION` file may belong to the game itself.

When the project and template make conflicting changes to a managed file, the command shows the conflict and stops before applying the plan. Save your customization outside the conflicting path. If the template still includes the file, put an exact copy of either the base version or the incoming version at that path. If the template removes the file, save your copy under another name and remove the old path. Run the preview again, then apply the update. Reapply any relevant customizations and review `git diff` and `git status` before committing.

## Recover from an interrupted operation

The updater writes each file by replacement and writes the manifest last. If a write fails, it attempts to restore files it has already changed. An abrupt interruption such as a power outage can leave partial changes and the `.studio/lifecycle-pending` directory. The command blocks new operations while that directory exists.

Confirm the previous process has ended. Back up the working tree, review `git status`, and use your commit or backup to restore the affected files and manifest to their previous state. Once you have restored that state, remove `.studio/lifecycle-pending` and rerun the preview. Recovery from an abrupt interruption is manual.
