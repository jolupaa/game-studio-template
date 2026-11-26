# Unreal Engine

The adapter detects `*.uproject` files and reads `EngineAssociation`, which can be an identifier for a custom installation. It reads the engine version from `Engine/Build/Build.version` when that file is accessible. If there are multiple descriptors, use `--project` to select the exact file. Set `STUDIO_UNREAL_ROOT` for an installation outside `PATH`, or use `--executable` if you know the executable path.

| Operation | Options and verification |
| --- | --- |
| `open` | Opens the project descriptor in the GUI. Check the startup map and editor log. |
| `compile` | Prepares a command for UnrealBuildTool's `Build.sh` or `Build.bat`. Requires `--target GameEditor` and `--platform Linux\|Win64\|Mac`. The default `--configuration` is `Development`. Requires the appropriate SDK and compiler. |
| `test` | Requires an Automation test name or prefix via `--filter`. Accepts `--output` for the report directory. Uses NullRHI. For graphics tests, use Automation in the GUI or the project's CI configuration. Check which tests ran and their results. |
| `build` | Prepares `RunUAT BuildCookRun` to compile, cook, stage, package, and archive. Requires `--platform` and `--output` for the archive directory. Check the configured maps and the log path printed by UAT. |
| `import` | Requires a trusted script via `--script` and the Python Editor Script Plugin enabled. Use a script that runs `AssetTools` import tasks and explicitly saves the result. Check the destination, changes, and log. In the GUI, use the Content Browser. |

The inventory points to the project's `Saved/Logs` directory. For the editor and UBT, pass `--log` with an absolute path or a path relative to the project root. On Windows, compile and build plans point to Epic's `.bat` scripts. Review the paths and run the scripts manually from the appropriate development environment. On Unix, the installation must include the engine scripts.

```sh
python3 .studio/scripts/studio.py integrations command unreal build --project /path/to/Game.uproject --platform Linux --output builds/linux --json
```

## Official references

[Editor command-line arguments](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-command-line-arguments-reference) · [UnrealBuildTool](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-build-tool-in-unreal-engine) · [Running Automation tests](https://dev.epicgames.com/documentation/en-us/unreal-engine/run-automation-tests-in-unreal-engine) · [Build and packaging operations](https://dev.epicgames.com/documentation/en-us/unreal-engine/build-operations-cooking-packaging-deploying-and-running-projects-in-unreal-engine) · [Editor scripting with Python](https://dev.epicgames.com/documentation/en-us/unreal-engine/scripting-the-unreal-editor-using-python) · [AssetTools](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/AssetTools)
