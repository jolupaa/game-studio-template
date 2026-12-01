# Studio verification

## Studio 2.2.0 · Adversarial playtesting

The public CLI installed six roles and 77 skills in each client on Linux. An upgrade from the committed 2.1.0 template retained the game's brief, its QA model override and its two-worker limit. Online validation accepted the default Codex route and the Claude Code route used for evaluation. The isolated suite passed 252 tests on Python 3.10 and 3.14.

The initial Emberhold candidate received independent failing verdicts from QA and the adversarial specialist. The gate verified both receipts and rejected the candidate with five open blocker IDs. A separately dispatched developer corrected seven shared root causes and retained 18 passing regression tests. Two new reviewer worktrees then ran 20 fresh cases apiece, checked the corrected artifact and closed all 16 previously reported findings. The release gate passed and `finish --release` archived the Run after all worker resources were released. QA still flagged a progression design risk if players sell both quest ingots, and an ambiguity about the area behind a locked door. [Candidate evidence and remaining risks](evaluations/emberhold/release-check.json)

In the controlled blind comparison, QA alone and the combined arm both found all seven seeded defects. The adversarial reviewer caught an economy defect missed by its paired half-budget QA reviewer. The evaluation preserves the findings, trace counts, elapsed time, model usage and an earlier pilot that exceeded its rules. [Benchmark results](evaluations/emberhold/README.md)

Separate headless movement, collision and jump checks passed in Godot 4.7.2, Unity 6000.5.3f1 and Unreal 5.9 preview 2. Unity exercised fixed physics steps in the editor. Packaged builds, graphical play, live editor MCP connections and other operating systems were outside this check. [Engine commands, measurements and limitations](ENGINE_PLAYTEST_VERIFICATION.md)

## Studio 2.1.0 · Engine tools and role skills

On 27 November 2026, the public `init --apply` installed 65 skills for each client and prepared the Blender and Godot runtimes from fresh caches in a temporary Linux game project. Repeating `install --apply` preserved the files. The director prompt contained its assigned skills. Online validation accepted the README's model example, an all-Codex team and an all-Claude Code team. Updating a separate 2.0.0 game installed the skills and retained its brief.

All 115 tests passed on Python 3.10 and 3.14. The Godot server returned the version of a real Godot 4.7.2 executable. Blender 5.3 loaded the matching add-on in an isolated profile. Unity and Unreal project files were checked with fixtures. Live sessions in those two editors and execution on Windows and macOS remain unverified. [Engine verification details](ENGINE_TOOLS.md#verification-record-2026-11-27-linux)

## Studio 2.0.0 · Native Claude Code

On 26 November 2026, the studio's online validation resolved all five configured roles against Orca 1.4.277 and the signed-in provider catalogs. Claude Code 2.1.332 reported a first-party subscription and returned both aliases in its native `initialize` response. Each advertised `medium` effort.

| Role | Orca provider and selector | Model observed |
|---|---|---|
| Game Director & Executive Producer | `codex/gpt-6.2-astra` | GPT-6.2 Astra |
| Game Designer | `claude/opus` | `claude-opus-5-5` |
| Technical Director & Gameplay Developer | `claude/sonnet` | `claude-sonnet-5-5` |
| Art & Content Director | `claude/sonnet` | `claude-sonnet-5-5` |
| QA Engineer & Playtester | `codex/gpt-6.2-sol` | GPT-6.2 Sol |

Two native Orca workers completed release tasks in separate worktrees. Opus delivered the provider regression tests and Sonnet updated the English user guides. The director reviewed and integrated both commits and released both workers. Run `python .studio/scripts/studio.py doctor` to see the aliases, model IDs, and efforts available on your installation. Run `python .studio/scripts/studio.py validate --online` to check the configured roles. [Model customization](CUSTOMIZATION.md)

All 56 regression tests passed on Python 3.11 and 3.14. A temporary game initialized with the published 1.0.0 template was upgraded through the public CLI. The preview preserved the 1.0.0 manifest, applying the update recorded 2.0.0, and online validation confirmed all five role assignments. The game's brief and its local worker limit survived the upgrade.

## Studio 1.0.0 · Original acceptance run

Release checks were performed on CachyOS Linux x86-64 on 26 November 2026. The template contained only its initial Git commit at the start of the build. All acceptance projects, worker checkouts, runtime identifiers, and fixture outputs stayed outside the distribution.

### What ran

| Check | Observed result |
|---|---|
| Configuration and public CLI | Five permanent roles loaded. Online validation checked the effective model and effort pairs, authentication, runtime reachability, and required Orca options. Orca's installed parser accepted the setup hook, startup policy, and terminal tab. |
| Official skills | Installed `orca-cli` and `orchestration` from the version-matched bundle after inspecting the installation plan. Repeating setup reported no changes. Both skill guides are in English. |
| Regression suite | 47 tests passed on both Python 3.11 and 3.14. Tests cover configuration, provider probes, dependency and concurrency policy, retry accounting, installation, conflicts, updates, and adapter command construction. Some unit tests use controlled provider responses. |
| New project | Initialized a separate repository and a clone of the template through the public CLI. Preview left the target untouched. Repeating apply preserved the installation. Project memory was created in the destination. |
| Existing project and upgrade | Installed into a temporary project with existing instructions, native Orca configuration, README, project descriptor, and binary data. Tested an upgrade from 1.0.0 to a temporary 1.0.1 distribution. Project files, local model settings, custom workflow text, and project memory survived. |
| Live studio | The configured director started as a Codex chat in a dedicated Orca project. Four native Tasks each ran once, in four distinct worktrees. Design and art ran independently. Orca recorded both as development prerequisites and development as the QA prerequisite. The studio rejected an early dispatch before either prerequisite started. |
| Review and recovery | After inspecting and integrating commits, the director received a native question from QA and replied. QA observed exit codes 0, 1, and 1 for the valid fixture and two independently altered inputs. The director resumed the same Run, saw the four completed tasks, released all four workers, committed the delivery record, and archived the local session. The release verifier independently replayed the check against Orca and Git. |

The live run exposed a compatibility issue in the verifier. Orca can omit the dispatch ID from a settled task record. The verifier now joins native worker records by task ID. The same correction applies to retry selection. Reverification used the original successful dispatches. The exact test and repeatable commands are in the [acceptance procedure](../.studio/tests/LIVE.md) and [orchestration guide](ORCHESTRATION.md).

### Team used in the 1.0.0 run

| Role | Provider, model and effort | Live evidence |
|---|---|---|
| Game Director & Executive Producer | Codex · `gpt-6.2-astra` · high | The launch submitted the configured model and effort. Orca acknowledged delivery to a structured Codex chat. The director coordinated the full Run. |
| Game Designer | Codex · `gpt-6.2-astra` · medium | Delivered the design literal. The settled dispatch retained its effective launch settings. |
| Technical Director & Gameplay Developer | Codex · `gpt-6.2-sol` · medium | Delivered a runnable checker based on the two integrated inputs. |
| Art & Content Director | Codex · `gpt-6.2-sol` · medium | Delivered the accessible text label specified for this test. |
| QA Engineer & Playtester | Codex · `gpt-6.2-sol` · medium | Tested the integrated commit in an independent worktree and reported reproducible results. |

Codex was signed in through ChatGPT. Its live app-server catalog returned `gpt-6.2-astra`, `gpt-6.2-sol`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`, `gpt-6-sol`, `gpt-6-luna`, `gpt-5.6-sol`, `gpt-5.6-terra`, and `gpt-5.6-luna`. The two selected models advertised low, medium, high, xhigh, max, and ultra.

### Host and tool coverage

| Component | Version or observation |
|---|---|
| Orca CLI and desktop runtime | 1.4.277, connected locally |
| Codex | 0.172.0, signed in with ChatGPT. |
| Git / Git LFS / GitHub CLI | 2.56.1 / 3.8.1 / 2.105.0. GitHub CLI was authenticated. The repository had no configured remote. |
| Shell and language runtime | Bash 5.3.20, Python 3.14.10. The suite also ran on Python 3.11. |
| Unity / Unreal Engine | Unity Hub editor 6000.5.3f1. Unreal Engine 5.9.0 preview 2 was present outside PATH and detected with an explicit engine root. |
| Blender / Godot | Blender 5.3.0 imported a temporary glTF. Godot was unavailable in the host inventory. |
| Asset and build utilities | FFmpeg/FFprobe n9.1, ImageMagick 7.1.2-36, CMake/CTest 4.5.1. The local diffusion CLI was unavailable. |
| GUI automation | The local Orca Linux provider advertised accessibility snapshots, screenshots, clicks, and text entry. The acceptance run used CLI operations. |

### Coverage of the original run

- The acceptance fixture validates orchestration and independent review. Engine builds, commercial platform signing, interactive playtests, and subjective game quality require an actual game project.
- Windows and macOS execution remain unverified. Engine command plans require the matching editor, SDK, and project settings. The live run used the local Linux host and Codex.
- Returning to the same checkout and rebinding the Run were tested. A physical reboot, a forced termination mid-update, and recovery after losing the Orca database were outside the run. The [update guide](UPDATING.md) describes how to recover a partially written installation.

## Publication

After local acceptance, the owner authorized publication. GitHub reported public visibility, `main` as the default branch, and the template flag enabled. [Public template repository](https://github.com/jolupaa/game-studio-template)
