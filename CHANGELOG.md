# Changelog

## 2.0.0 · 2026-11-26

Design now uses Opus through Claude Code. Gameplay development and art use Sonnet through Claude Code. The director and independent QA continue to use Codex. The supported provider IDs are `claude` and `codex`. The studio checks Claude Code's native sign-in, live model catalog, and supported reasoning effort before dispatch. Existing projects with provider overrides should follow the [2.0 migration](docs/UPDATING.md#upgrading-from-10-to-20).

## 1.0.0 · 2026-11-26

Initial template release. It includes five roles, locally configurable settings, native Orca orchestration, previewable installation and updates, separate project records, tool adapters, and regression tests. This release establishes the initial format. Future incompatible migrations require a major version and a documented migration procedure.
