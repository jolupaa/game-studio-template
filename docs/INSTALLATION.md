# Install the template

You need Python 3.10 or later, Git, and a trusted template checkout with the desired version at `HEAD`. Run the commands below from that checkout and use the game repository root as the destination.

Each command shows a preview. Run it again with `--apply` to apply the plan to the working tree. If the command finds conflicts, it exits with a nonzero status.

The preview includes the project skills, MCP client files and detected editor bridges. Applying the plan also fetches the pinned engine server packages using `uvx` and npm. Add `--skip-downloads` for offline installation, or `--blender-user-addon` to also copy the matching add-on into your Blender profile. Start each editor bridge as described in the [engine tool guide](ENGINE_TOOLS.md).

## Create a repository for a new game

```sh
python3 -B .studio/scripts/studio.py init "/path/my game"
python3 -B .studio/scripts/studio.py init "/path/my game" --apply
```

The command creates the destination if needed and initializes Git if the directory has no repository. You can omit the destination if you are already in the game directory and invoke the template's `studio.py` by its absolute path.

To turn a template clone into a game repository, enter the clone and specify the destination explicitly.

```sh
python3 -B .studio/scripts/studio.py init .
python3 -B .studio/scripts/studio.py init . --apply
```

## Add the studio to an existing game

```sh
python3 -B .studio/scripts/studio.py install "/path/my game"
python3 -B .studio/scripts/studio.py install "/path/my game" --apply
```

`install` requires the root of an existing Git repository. It looks for Godot, Unity, and Unreal Engine markers in the root directory and in files in the index. If it finds multiple engines or too little evidence, it leaves the engine unconfirmed in the initial project state.

The installer preserves project-owned copies of `README.md`, `AGENTS.md`, `orca.yaml`, `VERSION`, and `CHANGELOG.md`. It appends ignore rules for `.studio/local/` and `.studio/state/` to `.gitignore` as needed, preserving existing rules. If Git already tracks files in those directories, review their contents and remove them from the index before installation. If a rule in `.studio/.gitignore` overrides an exclusion, fix it before running the installer again.

The initial project records go in `studio-project/brief.md` and `studio-project/status.md`. The installer preserves existing records. The `.studio/managed.json` manifest records the template version and SHA-256 hashes of managed files. Track the shared project records, manifest, and studio files in Git. Run `git status` from the game repository and record the installation in a dedicated commit.

Rerun the same command after an interrupted download to finish provisioning. With the same studio version, rerunning `init` or `install` can also restore missing engine connections and skill directories. To install a different version, follow the [update guide](UPDATING.md).
