---
name: fault-injection
description: >
  Injects deterministic faults into your game's own subsystems through test doubles and
  seams it already owns: failed asset loads, failed or full save writes, duplicated,
  delayed or reordered in-process events, clock jumps, controller disconnects and focus
  loss, then checks that the game degrades gracefully without losing progress. Use when
  hardening a release, when crash reports show missing assets or save failures, when
  events fire twice, or to prove a fallback works. Not for attacking infrastructure, other
  people's services or network testing.
---

# Fault Injection

Fault injection makes the failures that happen on players' machines happen on purpose, in
a test, at a chosen moment. Every fault goes through a seam the game already has, so the
test controls it completely and reruns it exactly.

## Standalone use

Run `python3 scripts/fault_matrix.py --demo` from this skill’s directory for the standalone fixture.
Optional Game Studio Suite companions mentioned below include `save-state-integrity`.

## Procedure

1. **List the dependencies** that can fail in the field: asset or bundle loading, save
   storage, platform services (achievements, cloud), audio device, controller, clock,
   in-process event or message queue, and for online games the local session layer.
2. **Put a seam in front of each one:** an interface, autoload or service locator the test
   can replace with a double. No seam means no reliable injection; adding it is the first fix.
3. **Write fault plans** as data: which call fails, how (exception, empty result, delay,
   duplicate, reorder), and on which call number. Include controls that should pass for
   every version (baseline, harmless reorderings), so a passing result means something.
4. **State the expected degradation** for each plan: placeholder asset shown, error toast and
   retry, previous save kept, event applied once, game paused on controller loss.
5. **Run each plan** on a scripted session and check: no unhandled exception, progress kept,
   no duplicated rewards, the player is told when they must act.
6. **Fix and rerun** the whole matrix.
7. `scripts/fault_matrix.py` is a runnable reference: six plans (two controls) expose a
   missing asset fallback, a save that is cleared before the write succeeds, and a pickup
   credited twice.

## Engine tools

- **Godot:** replace autoloads in tests (`get_tree().root` child swap before the scene
  starts) or inject services through exported properties; `ResourceLoader.load()` behind a
  loader script you can stub; `Input.joy_connection_changed` can be emitted from a test.
- **Unity:** inject interfaces with your DI setup or `ScriptableObject` services; stub
  Addressables loads behind an interface; `InputSystem.RemoveDevice()` in an
  `InputTestFixture` simulates disconnects; `LogAssert.Expect` asserts the logged error.
- **Unreal:** subsystems (`UGameInstanceSubsystem`) behind interfaces swapped in Automation
  tests. Model delayed or duplicated gameplay events with an in-memory queue double.
- **Saves:** combine with `save-state-integrity` for interrupted writes.

## Verification

Each fault plan fails on a build without the corresponding handling, every plan passes on
the fixed build, and controls pass on both.

## Failure patterns

| Pattern | Cause |
| --- | --- |
| Crash on a missing optional asset | No fallback; load returned null and was used |
| Progress lost after "disk full" | Old save removed before the new one was confirmed |
| Double reward after a stutter | Event handlers not idempotent; dedupe by event or item ID |
| Game frozen after controller unplug | No pause or reconnect prompt |
| Fault test flaky | Fault triggered by time instead of call count |

## Limits

Doubles simulate the failure modes you thought of. Platform-specific failures (console
storage quotas, suspend and resume) need platform test tools in addition.

## Done when

Every field-relevant dependency has a seam and at least one fault plan with a stated
degradation, the matrix passes on the target build, and new dependencies get a plan when
they are added.
