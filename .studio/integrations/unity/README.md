# Unity

The adapter detects `ProjectSettings/ProjectVersion.txt`. The inventory displays `m_EditorVersion` separately from the installed editor version. The adapter looks for the pinned version in the standard Unity Hub locations. If the project specifies no version, the adapter prefers the newest editor installed through Hub. As a fallback, it searches `PATH` for `Unity` or `Unity.exe`. Specify a custom installation with `--executable` or `STUDIO_UNITY_EXECUTABLE`. Before opening or checking a project, confirm that the versions match and that the editor has a license and the required platform modules.

| Operation | Options and verification |
| --- | --- |
| `open` | Opens the GUI with `-projectPath`. Check the Console and the initial scene. |
| `compile` | Opens in batch mode and exits after startup and the active script refresh. This can populate `Library/`. Check the exit code and compilation log. |
| `test` | Uses Unity Test Framework. Requires `--output resultados.xml` and accepts `--platform EditMode` or `PlayMode`. Review the XML and the number of tests run. Use the editor for suites that require graphics. |
| `build` | Requires `--platform linux64\|win64\|macos` and `--output` with the executable or bundle path. It uses the enabled scenes and the project's build modules. For additional profiles or platforms, use the build method defined by the project. |
| `import` | With no options, Unity processes the files in `Assets/` during batch startup. Use `--input` for a reviewed `.unitypackage`. Check the imported files and metadata. |

Batch commands write to stdout with `-logFile -`. Pass `--log` to select a file. The inventory shows the usual location of `Editor.log`. Run one instance per project.

```sh
python3 .studio/scripts/studio.py integrations command unity test --project /ruta/juego --platform EditMode --output resultados.xml --log unity.log --json
```

## Official references

[Installing Unity Hub](https://docs.unity3d.com/es/2020.2/Manual/GettingStartedInstallingHub.html) · [Editor command-line arguments](https://docs.unity3d.com/6000.0/Documentation/Manual/EditorCommandLineArguments.html) · [Unity Test Framework](https://docs.unity3d.com/Packages/com.unity.test-framework@1.4/manual/reference-command-line.html) · [Building a player](https://docs.unity3d.com/6000.0/Documentation/Manual/build-command-line.html) · [Log files](https://docs.unity3d.com/es/current/Manual/LogFiles.html)
