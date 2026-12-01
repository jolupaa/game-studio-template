---
name: property-based-testing
description: >
  Writes property-based tests for game logic: inventory and stacking, damage and stat
  formulas, crafting, save round trips, turn order, deck shuffles, grid and pathfinding
  rules, with generated inputs, shrinking to a minimal counterexample, pinned seeds and
  stateful (model-based) tests over sequences of player actions. Uses Hypothesis,
  fast-check, FsCheck or CsCheck, proptest or a dependency-free seeded loop for GDScript.
  Use when hand-picked examples feel thin, a rule must hold for all inputs, a refactor
  needs an oracle, or a failing random test needs shrinking. Not for random input
  campaigns against a whole build (fuzz-testing) or test-suite strength (mutation-testing).
---

# Property-Based Testing for Game Logic

An example test checks one case. A property states a rule for every input in a domain and
lets a generator search for the counterexample, then shrinks it to the smallest case that
still fails. Game rules are full of such rules.

## Standalone use

Run `python3 scripts/mini_pbt.py --demo` from this skill’s directory for the standalone fixture.
Named engine and design skills are optional, separate installs. The fixture runs with Python alone.

## Choosing the property

Assert the strongest property the code supports:

| Property | Game example |
| --- | --- |
| Invariant | HP stays in `[0, max]`; stacks hold `1..stack_size` of one kind |
| Conservation | items held == added - removed - rejected; gold is moved, not created, by trades |
| Round trip | `load(save(state)) == state`; `parse(export(level)) == level` |
| Oracle | optimized pathfinder length == simple BFS length on small grids |
| Idempotence | applying the same pickup event twice == once |
| Metamorphic | mirroring a symmetric level mirrors the AI's path; doubling armor never raises damage |
| Commutativity | the order of two independent buffs does not change final stats |

Avoid restating the implementation (`damage(a, b) == a - b // 2`) and avoid filters that
reject most inputs; generate valid inputs directly.

## Procedure

1. **Pick the unit** whose rules are written down: a formula, a data structure, a reducer
   from (state, action) to state.
2. **Write the generator** with the domain's real bounds (stack sizes, level ranges, item
   kinds). For sequences of actions, generate lists of player actions; this is stateful
   testing.
3. **Check properties after every action**, not only at the end, so shrinking points at
   the first bad step.
4. **Fix the seed and budget** for CI (for example 200 to 500 examples, no wall-clock
   deadline) and print the seed on failure.
5. **Shrink, then pin.** Turn the minimal counterexample into a plain example test so the
   regression is kept even if generators change.
6. `scripts/mini_pbt.py` is a runnable, dependency-free reference: it finds an inventory
   overflow bug in 300 examples and shrinks an 11-step failure to 2 steps.

## Engine and language tools

- **Python tools and prototypes:** Hypothesis `@given`, `@settings(derandomize=True,
  max_examples=300, deadline=None)`, `hypothesis.stateful.RuleBasedStateMachine` for
  action sequences.
- **JS/TS (Phaser, PixiJS, three.js):** fast-check `fc.assert(fc.property(...), {seed,
  numRuns})`; `fc.commands` with `fc.modelRun` for stateful tests.
- **C# (Unity, Godot .NET):** FsCheck or CsCheck in NUnit EditMode tests; keep the logic in
  plain C# classes so tests do not need a scene.
- **Rust (Bevy):** proptest with `prop_compose!`; test systems on a `World` built in the test.
- **GDScript:** no maintained PBT library is assumed. Use a seeded
  `RandomNumberGenerator` loop in the `godot-gdscript-headless-testing` runner and port the
  shrink loop from the reference script; gdUnit4's fuzzer arguments give seeded inputs.
- **Unreal C++:** a seeded `FRandomStream` loop inside an Automation Spec, with the failing
  seed in the error message.

## Verification

The property fails on a build with a seeded bug and reports a shrunk counterexample, passes
on the fixed build for the full budget, and the counterexample is pinned as an example test.

## Failure patterns

| Pattern | Fix |
| --- | --- |
| Passes instantly, tests nothing | Generator filtered almost every input; generate valid inputs |
| Flaky in CI | Unpinned seed or wall-clock deadline |
| Counterexample is huge | Shrinking not set up for the custom generator; compose from built-ins |
| Property restates the code | Pick an invariant, oracle or round trip instead |

## Limits

Properties cover the domain the generator produces; bugs outside it stay hidden. Adding a
PBT library is a dependency decision for the project owner; propose it with the concrete
property first.

## Done when

Each targeted rule has a property that fails on a seeded bug, passes with a pinned seed and
budget on the target build, and every found counterexample is kept as an example test.
