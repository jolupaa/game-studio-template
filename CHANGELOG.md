# Changelog

## 2.1.0 · 2026-11-27

The installation commands provision project skills and MCP connections for Blender, Unity, Unreal Engine and Godot in Claude Code and Codex. Each role receives its own skill list. Game projects can change a role's skills, model and provider in local configuration. The director and QA can now switch between Codex and Claude Code with the same three model settings as the other roles. [Engine tool setup](docs/ENGINE_TOOLS.md)

## 2.0.0 · 2026-11-26

Design now uses Opus through Claude Code. Gameplay development and art use Sonnet through Claude Code. The director and independent QA continue to use Codex. The supported provider IDs are `claude` and `codex`. The studio checks Claude Code's native sign-in, live model catalog, and supported reasoning effort before dispatch. Existing projects with provider overrides should follow the [2.0 migration](docs/UPDATING.md#upgrading-from-10-to-20).

## 1.0.0 · 2026-11-26

Initial template release. It includes five roles, locally configurable settings, native Orca orchestration, previewable installation and updates, separate project records, tool adapters, and regression tests. This release establishes the initial format. Future incompatible migrations require a major version and a documented migration procedure.
