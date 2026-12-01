---
name: fuzz-testing
description: >
  Game input fuzzing: drives your game's rules with long seeded random sequences of the
  actions a player can press, and with generated level or content data that stays inside
  the game's own schema, checking invariants every tick and minimizing any failure to a
  short deterministic replay with delta debugging. Use when you want broad coverage of
  input combinations, a button-masher or monkey test, a crash that only some playtesters
  hit, or validation of procedurally generated or modded content against game rules. Not for
  binary, file-format or network fuzzing, and not for exhaustive short searches
  (gameplay-exploit-discovery).
---

# Fuzz Testing (game inputs and content)

Here fuzzing means: random but *valid* player inputs and schema-valid content, run against
the game's real rules for a fixed budget, with invariants as the oracle. Every failure
becomes a seed plus a minimized input file that replays deterministically.

## Standalone use

Run `python3 scripts/input_fuzz.py --demo` from this skill’s directory for the standalone fixture.
Optional Game Studio Suite companions mentioned below include `adversarial-playtesting`, `gameplay-exploit-discovery`, `property-based-testing`.
Named engine and design skills are optional, separate installs. The fixture runs with Python alone.

## Procedure

1. **Define the alphabet** as the actions the player has (move directions, jump, attack,
   interact, pause, menu confirm and back, wait), at the game's input granularity. For
   content fuzzing, define a generator that only produces data the editor could produce
   (valid tile IDs, room sizes in range, connected doors).
2. **Define the oracle** as invariants checked every tick: player inside walkable space, no
   unhandled error in the log, no NaN position, required UI focus present, game still
   advancing (no hang: tick counter increases).
3. **Make runs deterministic:** fixed timestep, seeded RNG for both the fuzzer and the game,
   fresh scene per episode.
4. **Run a campaign** of E episodes x S ticks per seed (for example 200 x 60 in CI, longer
   nightly). Weight the alphabet so rare actions still appear.
5. **On failure, cut and minimize:** keep the prefix up to the failing tick, then apply
   delta debugging (remove chunks while it still fails) to get a short replay.
6. **Store the replay** (seed, build, inputs) as a regression test and as a finding for
   `adversarial-playtesting` triage.
7. `scripts/input_fuzz.py` is a runnable reference: a seeded campaign finds a ceiling clip
   and minimizes a 60-input episode to `right x6, jump`, then shows the fixed jump passes.

## Engine tools

- **Godot:** gdUnit4 fuzzer arguments (`fuzzer := Fuzzers.rangei(...)`,
  `fuzzer_iterations`, `fuzzer_seed`) or a seeded `RandomNumberGenerator` loop that calls
  `Input.action_press()` / `action_release()` per physics frame in the
  `godot-gdscript-headless-testing` runner.
- **Unity:** a PlayMode test that feeds `InputTestFixture` with seeded `System.Random`
  choices each `WaitForFixedUpdate`; see `unity-input-system`. Log errors fail the test by
  default via `LogAssert`.
- **Unreal:** an Automation test or Gauntlet controller that injects Enhanced Input actions
  from an `FRandomStream`; see `unreal-enhanced-input`. The `unreal-5-9` skill (if
  installed) covers simulated keys and pads.
- **Content:** run the level generator or importer on generated, schema-valid data and
  validate with the same checks the editor uses; see `procedural-gen`.

## Verification

The campaign reports the seed and episode of each failure, the minimized replay fails
identically on rerun, and after the fix the same campaign at the same budget passes.

## Failure patterns

| Pattern | Fix |
| --- | --- |
| Failures do not replay | Hidden nondeterminism: real time, unseeded RNG, async loading |
| Campaign never fails, never explores | Alphabet too uniform; weight actions, add `hold` durations |
| Minimized replay depends on state from an earlier episode | Scene not reset between episodes |
| Only "no crash" checked | Add game invariants; crashes are the smallest part of what breaks |

## Limits

Random search is good at breadth and bad at deep, specific setups; pair it with
`gameplay-exploit-discovery` for short exhaustive search and `property-based-testing` for
unit rules. This skill does not mutate raw bytes, files or network traffic.

## Done when

The campaign runs at a fixed seed and budget in CI, every failure found has a minimized
replay stored as a test, and the nightly budget and its result are recorded.
