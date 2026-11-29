# Engine playtest verification

Record of 29 November 2026, one Linux x86-64 host. It shows that a small movement mechanic can be exercised offline in three installed engines. It does not show that the studio can playtest an arbitrary project in them.

## Scenario

A 1 m body rests on a floor. Movement "right" is held for 120 ticks at 60 Hz (3 m/s), then one jump (5 m/s, gravity about 10 m/s²) is followed for 90 ticks.

- `wall`: a wall face at x = 3 m should stop the body centre near 2.5 m.
- `open` (control): without the wall the body should reach about 6 m.

Each scenario runs twice in one process. The same ranges apply to every engine: walked x 2.40–2.51 m (wall) or 5.80–6.10 m (open), resting and final height 0.45–0.56 m, jump rise 1.05–1.40 m, and the two repeats identical (reported as `repeat_identical`).

## Run it

```
python3 -B .studio/tests/engine_playtest_smoke/run.py \
  --godot <godot executable> \
  --unity <hub editor folder>/<version>/Editor/Unity \
  --unreal <installed engine folder> \
  --timeout 300
```

Give only the engines you have. Needs Linux, bubblewrap with overlay support and Python 3.10+. The script prints JSON and exits 0 when every requested engine passed, 1 otherwise, 3 on an unsupported host. It is not part of `studio.py test`. `--timeout` applies to each engine process, so Unreal can take twice that.

## Results

Three consecutive runs with all three engines passed, with identical positions across runs.

| Engine | Version | Walked x, wall / open (m) | Jump rise (m) | Time per run |
|---|---|---|---|---|
| Godot | 4.7.2.stable.official.ed1daf0bf | 2.495 / 6.000 | 1.29 | 0.3 s |
| Unity | 6000.5.3f1 | 2.500 / 6.000 | 1.21 | about 12 s |
| Unreal | 5.9.0 preview 2, changelist 60738873 | 2.499 / 6.000 | 1.25 | build about 26 s, run about 4 s |

Heights differ because the engines integrate and rest contacts differently (Unreal's character floats about 2 cm above the floor). Times are from small, fresh projects on a 32-thread machine and are not performance measurements.

## What each check exercises

| | Godot | Unity | Unreal |
|---|---|---|---|
| Host process | `--headless --fixed-fps 60` game loop | Editor in `-batchmode -nographics` | Editor commandlet with `-nullrhi` |
| Build step | GDScript loaded at run time | Editor compiles C# | UnrealBuildTool compiles a C++ module |
| Movement | `CharacterBody3D.move_and_slide` | Rigidbody velocity, `Physics.Simulate` | `ACharacter` and `CharacterMovementComponent` in a transient world |
| Input | Synthetic key events through `InputMap` | **None.** The script sets velocity | `AddMovementInput` and `Jump` calls, no devices or bindings |
| Not exercised | Exported build | Play mode, `MonoBehaviour` updates, Input System, player build | PIE, packaged build, Blueprints, Enhanced Input, maps and assets |

None of them rendered a frame, played audio, used a physical device or took a screenshot. Fun, feel, readability and visual defects remain unverified.

## Isolation

Each engine process ran under bubblewrap with no network, private `/tmp` and `/run`, a cleared environment and an empty home folder inside a disposable directory, deleted afterwards. The engine installation and the rest of the filesystem were read-only. Ending the sandbox ends its child processes. Afterwards no process or disposable directory started by these runs remained.

Unity needs its existing licence, so its two per-user data folders were mounted with writes discarded. The cached licence worked offline in these runs; the log also reported that no access token was available. A host without a cached licence is expected to fail, and that case was not tested.

This protects your settings and projects from the engines' writes. It is not a boundary for untrusted code: the processes can read anything you can read outside your home folder, plus the mounted engine and Unity data.

## Problems met while building the check

- **Unity, first attempt:** timed out after 420 s. Its log was discarded, so the cause is unknown. It did not recur.
- **Unity, new project:** the editor tried to add packages from its online registry and exited. Marking the folder with `ProjectVersion.txt` let it continue; it still logs failed network lookups.
- **Unity, open control:** the body stopped at 5.6 m because default collider friction slowed the velocity-driven body. The fixture now uses a frictionless material. This was a fixture error that the control exposed.
- **Unreal, empty home:** UnrealBuildTool tried to create user folders inside the read-only engine until the usual home folders existed.
- **Unreal startup errors:** with plugins disabled, the engine logs two `RendererSettings` errors about `fx.GPUSimulationTextureSizeX/Y`. The commandlet exits with the scenario's own result, and the runner lists such lines in `engine_errors`. A Zen utility warning also appears.

Use `--keep` to retain the project and logs for diagnosis. Raw engine logs can contain licence, account and machine details; do not commit or share them.

## Limits and unverified environments

- `studio.py integrations detect` found Unity and reported Godot and Unreal as not detected, since neither was on `PATH`. All paths here were given explicitly.
- The Godot executable was an earlier temporary copy of the 4.7.2 release. It matched the archive beside it; no upstream checksum was checked offline.
- Unreal is a preview version; names and behaviour may change.
- Not run: Windows, macOS, other engine versions, GPU or display sessions, mobile, console or web targets, live editor or MCP connections, and any real project.
- Repeatability was observed on one machine only. It is not a cross-platform determinism claim.
- `gameplay-replay` covers line-oriented Python games; these engine checks are separate from it.
