---
name: save-state-integrity
description: >
  Verifies that your game's saves survive real play: round trip at every step of a
  scripted session, interrupted writes at every cut point, version migration from old
  saves, load of truncated or checksum-mismatched copies of the game's own saves, and
  save-reload-continue equivalence. Uses an in-memory or temp-directory file store so it
  runs headless in CI. Use when adding or changing a save field, before a patch that
  changes the format, when saves corrupt after a crash, or when a reload changes game
  state. Builds on save-systems for the design. Not for cloud or platform storage APIs.
---

# Save-State Integrity

A save system is correct when every state the player can reach survives save and load
unchanged, a write interrupted at any moment leaves a loadable save, and every older
format still loads. Each is a mechanical check.

## Standalone use

Run `python3 scripts/save_roundtrip.py --demo` from this skill’s directory for the standalone fixture.
Named engine and design skills are optional, separate installs. The fixture runs with Python alone.

## Procedure

1. **Read the design** in `save-systems` (atomic write, versioning, migration) and list
   the fields of the save schema.
2. **Round trip during play.** Drive a scripted session with normal inputs; after every
   step save, load into a fresh game and compare the full state (or a canonical hash of
   it). Comparing only a few fields misses the forgotten one.
3. **Reload equivalence.** From a mid-session save, continue the same inputs in two runs,
   one with a save and reload in between; the final states must match.
4. **Interrupted writes.** Route file I/O through a seam. Simulate power loss by stopping
   the write after N bytes for a spread of N across the file. After each, load must return
   the previous or the new save, never an exception or a mix.
5. **Damaged copies.** Load truncated copies and copies with a wrong checksum of the
   game's own saves; the game must refuse them with a clear message and keep the backup.
   Use a handful of structured cases, not random bytes.
6. **Migration.** Keep one real save per shipped format version as a fixture; each must
   load into the current version with documented defaults.
7. `scripts/save_roundtrip.py` is a runnable reference with all of the above on an
   in-memory store: it catches a dropped field and a torn in-place write.

## Engine tools

- **Godot:** `FileAccess` to a `user://` temp path, then `DirAccess.rename_absolute()` for
  the atomic swap; compare states with `var_to_bytes()` or a canonical JSON. Run in the
  `godot-gdscript-headless-testing` runner.
- **Unity:** write to `Application.temporaryCachePath` in tests; `File.Replace` for the
  atomic swap on desktop; compare with `JsonUtility.ToJson` of both states in an EditMode test.
- **Unreal:** `USaveGame` with `UGameplayStatics::SaveGameToMemory` /
  `LoadGameFromMemory` for in-memory round trips in an Automation test; version through a
  custom version field and `Serialize` overrides.

## Verification

All four checks pass on the target build, fail on a build with a deliberately dropped field
or a non-atomic write, and each shipped format version has a fixture that loads.

## Failure patterns

| Pattern | Cause |
| --- | --- |
| Reload changes state | Field not serialized, or derived state not rebuilt on load |
| Save gone after a crash | In-place write; use temp file, verify, rename |
| Old saves fail after a patch | No version field or missing migration step |
| Round trip passes, reload continue diverges | RNG state, timers or AI state not saved |
| Float positions drift | Text serialization loses precision; store exactly or round on purpose |

## Limits

In-memory interruption models a stop at a byte boundary; real file systems also reorder
writes, so keep the rename-after-flush pattern. Platform save APIs (console, cloud) need
their own certification tests.

## Done when

Round trip and reload equivalence hold for a full scripted session, every interruption
point leaves a loadable save, damaged copies are refused safely, and every shipped format
has a migration fixture.
