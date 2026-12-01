---
name: mutation-testing
description: >
  Measures whether your game's tests would catch real bugs by mutating gameplay code
  (flip a comparison, change a constant by one, swap min and max, invert a condition) and
  checking that some test fails for each mutant. Reads survivors as missing boundary tests
  or argued-equivalent mutants. Uses mutmut or cosmic-ray, Stryker, Stryker.NET or
  cargo-mutants, or a small AST mutator. Use when coverage looks high but bugs still ship,
  before trusting a test suite as a refactor safety net, or to find which design
  boundaries (crit thresholds, caps, floors) are untested. Not for writing the first tests
  of a system (property-based-testing) or for game balance.
---

# Mutation Testing for Gameplay Code

Line coverage says code ran; mutation testing says the tests would notice if it were wrong.
Each mutant is one small plausible bug. A mutant that survives the suite marks behavior no
test pins down.

## Standalone use

Run `python3 scripts/mutate_rules.py --demo` from this skill’s directory for the standalone fixture.
Named engine and design skills are optional, separate installs. The fixture runs with Python alone.

## Procedure

1. **Scope it.** Pick rule-heavy code with existing tests: damage, stats, cooldowns,
   inventory, economy, progression checks. Leave out rendering, UI layout and generated code.
2. **Make the suite fast and deterministic** first; every mutant reruns it. Seed randomness
   and remove real-time waits.
3. **Run the tool** on that scope (below). Record total, killed, survived and timed-out.
4. **Read each survivor** against the design document:
   - a boundary the design names but no test checks (crit at 95 vs 96, cap inclusive or
     not, armor floor) needs a boundary test;
   - a mutant no input can observe is *equivalent*: write down why, next to the mutant ID,
     and keep that list short and reviewed.
5. **Add tests, rerun** until every survivor is killed or argued equivalent.
6. **Gate on it** in CI for the scoped modules, with a mutation score threshold or "no new
   survivors".
7. `scripts/mutate_rules.py` is a runnable reference with Python's `ast`: a one-example
   suite kills 5 of 18 mutants on a damage rule; a boundary suite kills all but two
   mutants that are argued equivalent in the script.

## Engine and language tools

- **Unity / Godot .NET (C#):** Stryker.NET (`dotnet stryker`) against a plain C# test
  project that holds the rules; Unity's own assemblies are slow to mutate in place, so keep
  rules in an engine-free assembly.
- **JS/TS (Phaser, PixiJS, three.js):** StrykerJS with the project's test runner.
- **Rust (Bevy):** `cargo mutants` on the gameplay crate.
- **Python tooling and prototypes:** mutmut or cosmic-ray.
- **GDScript and Unreal Blueprints:** no maintained mutation tool is assumed. Mutate by
  hand on a scratch branch from a short list (each comparison and named constant in the
  rule file), run the `godot-gdscript-headless-testing` runner or Automation tests per
  mutant, and record results the same way.
- **Unreal C++:** no maintained tool is assumed; apply the same hand list to the rule
  functions and run the Automation Specs per mutant.

## Verification

Before: the survivor list names concrete lines and operators. After: each survivor is killed
by a new test or listed as equivalent with a reason, and the score is recorded with the
commit.

## Failure patterns

| Pattern | Fix |
| --- | --- |
| Hours per run | Narrow scope, speed up tests, run per changed file |
| Many timeouts | Mutant created an infinite loop; set a per-test timeout and count timeouts as killed |
| Survivors in logging or debug code | Exclude it from scope |
| "Equivalent" list keeps growing | Usually missing tests; challenge each entry |

## Limits

Mutants model small local bugs, not missing features or wrong design. Score is relative to
the scope; compare it across commits, not across projects.

## Done when

The scoped modules have a recorded mutation score, every survivor is killed or argued
equivalent in writing, and CI rejects new survivors in that scope.
