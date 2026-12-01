# Changelog

## 2.2.1

The director now receives the adversarial planning skill in its launch prompt. Design, development, art and QA receive applicable methods for handoffs and regressions. The independent specialist retains ownership of adversarial review and retesting. Release instructions use the validated singular `trigger` field.

## 2.2.0 · 2026-11-29

The studio adds a sixth role, the on-demand `adversarial` playtester (Codex, `gpt-6.2-astra`, `high`, one instance). It tests the game independently of QA. The director assigns it when a change touches a risk area, and a release candidate always needs it. The 12 new studio-authored adversarial testing skills bring the bundle to 77 skills. `release-check MANIFEST` passes a build only when QA and the adversarial playtester have each delivered separate, committed evidence about that exact revision and artifact. `run OBJECTIVE --release-candidate` marks a Run so that `finish RECORD --release MANIFEST` applies the same gate before closing it. `gameplay-replay GAME TRACE` replays player commands against a tracked Python game in a confined process, within the new `playtest_budget` settings (20 cases, 200 actions per case, 60 seconds, 512 MiB, 256 KiB of output). Projects with a custom team should check the new role with `validate --online`. [Adversarial testing](docs/ADVERSARIAL_SKILLS.md) · [Release gate](docs/RELEASE_GATE.md) · [Gameplay replay](docs/GAMEPLAY_REPLAY.md) · [Updating to 2.2](docs/UPDATING.md#upgrading-to-22)

## 2.1.0 · 2026-11-27

The installation commands provision project skills and MCP connections for Blender, Unity, Unreal Engine and Godot in Claude Code and Codex. Each role receives its own skill list. Game projects can change a role's skills, model and provider in local configuration. The director and QA can now switch between Codex and Claude Code with the same three model settings as the other roles. [Engine tool setup](docs/ENGINE_TOOLS.md)

## 2.0.0 · 2026-11-26

Design now uses Opus through Claude Code. Gameplay development and art use Sonnet through Claude Code. The director and independent QA continue to use Codex. The supported provider IDs are `claude` and `codex`. The studio checks Claude Code's native sign-in, live model catalog, and supported reasoning effort before dispatch. Existing projects with provider overrides should follow the [2.0 migration](docs/UPDATING.md#upgrading-from-10-to-20).

## 1.0.0 · 2026-11-26

Initial template release. It includes five roles, locally configurable settings, native Orca orchestration, previewable installation and updates, separate project records, tool adapters, and regression tests. This release establishes the initial format. Future incompatible migrations require a major version and a documented migration procedure.
