# Godot 4

The adapter detects `project.godot`. If `config/features` begins with a version number, the inventory shows it as an indication of the major and minor release series. Use `--probe` to check the executable version. If the project requires the .NET editor, select it with `--executable` or `STUDIO_GODOT_EXECUTABLE`.

| Operation | Options and verification |
| --- | --- |
| `open` | Opens the project with `--editor`. Check the scene tree and the Output panel. |
| `compile` | Requires a GDScript file via `--script` and prepares a `--check-only` command to check that the script parses. |
| `test` | Requires the project's headless test runner via `--script`. The runner must terminate and propagate its exit status. Review the log and test count. |
| `import` | Prepares a `--headless --import` command so the editor can process resources already copied into the project. Check for errors and inspect generated files. |
| `build` | Requires a preset from `export_presets.cfg` via `--preset` and a filename via `--output`. The build needs an editor executable, compatible export templates, and the destination directory. |

`--log` maps to `--log-file`. For C#, build through the .NET editor or use the SDK project the team already maintains. Test plugins may require their own arguments.

```sh
python3 .studio/scripts/studio.py integrations command godot build --project /path/to/game --preset 'Linux Demo' --output builds/game.x86_64 --log godot.log --json
```

## Official references

[Godot command-line interface](https://docs.godotengine.org/en/stable/tutorials/editor/command_line_tutorial.html) · [Exporting projects](https://docs.godotengine.org/en/stable/tutorials/export/exporting_projects.html) · [C# basics](https://docs.godotengine.org/en/stable/tutorials/scripting/c_sharp/c_sharp_basics.html)
