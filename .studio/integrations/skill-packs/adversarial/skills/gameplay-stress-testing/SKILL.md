---
name: gameplay-stress-testing
description: >
  Stress and soak tests for your game's systems under heavy but legal play: many
  entities, maximum spawn rates, long sessions, rapid scene changes and pause spam, with
  conservation invariants (pools, counters, listeners), bounded growth and per-frame
  budgets checked every tick. Use when a game slows down or breaks after long sessions,
  pools or spawners run dry, memory or entity counts creep up, or before a demo, jam
  build or release candidate. Pairs with performance-optimization for the fixes. Not for
  load-testing servers or networks, and not a replacement for real-device profiling.
---

# Gameplay Stress Testing

Stress testing pushes legal play to its extremes; soak testing keeps it going long enough
for slow leaks to show. Both need invariants checked every tick, because the visible
symptom (a missing projectile, a stutter) appears long after the cause.

## Standalone use

Run `python3 scripts/soak_pool.py --demo` from this skill’s directory for the standalone fixture.
Named engine and design skills are optional, separate installs. The fixture runs with Python alone.

## Procedure

1. **Pick the scenarios** from the design's worst cases: the most enemies on screen, every
   weapon firing, the longest expected session, menu and scene transitions on repeat,
   pause and unpause spam, window focus loss.
2. **Write conservation invariants** for each pooled or counted resource:
   `live + free == capacity`, signal or event listeners per object constant, timers active
   equal timers expected. These catch a leak on its first occurrence.
3. **Write growth bounds:** live entity count under the designed steady-state maximum,
   memory and node count flat after warm-up (compare minute 5 and minute 60), no growth in
   the number of scenes or orphan nodes after N transitions.
4. **Set budgets.** For CI use a deterministic proxy (operations, entity updates, physics
   bodies per tick); on hardware use frame time percentiles (p95, p99) from the profiler.
5. **Drive with scripted normal play** at fixed seed and fixed timestep, faster than real
   time where the engine allows, for a fixed tick count.
6. **Record the first failing tick and the trend.** `scripts/soak_pool.py` is a runnable
   reference: a projectile pool that leaks on hit is caught on tick 0 by the conservation
   invariant and only at tick 74 by a black-box probe, which is why invariants come first.
7. **Fix with `performance-optimization`** and rerun the same soak.

## Engine tools

- **Godot:** `Performance.get_monitor(Performance.OBJECT_NODE_COUNT)`,
  `OBJECT_ORPHAN_NODE_COUNT`, `MEMORY_STATIC`, `TIME_PHYSICS_PROCESS`; `Node.print_orphan_nodes()`;
  run long soaks headless with `--fixed-fps 60` and the `godot-gdscript-headless-testing`
  runner.
- **Unity:** Performance Testing package (`Measure.Frames()`, `Measure.Method()`),
  `ProfilerRecorder` for GC allocations and counts, `Time.captureFramerate` for fixed-step
  playback; Memory Profiler snapshots at start and end.
- **Unreal:** Gauntlet for long automated sessions; `stat unit`, `stat game`, `obj list`
  and `memreport -full` at checkpoints; Unreal Insights with `-trace=cpu,frame,memory`.
  The `unreal-5-9` skill (if installed) covers soaks with probes.

## Verification

Invariants hold for the full soak, growth after warm-up stays flat within tolerance, and
budgets hold at the chosen percentile. A deliberately leaking build fails on the first
leaking tick.

## Failure patterns

| Pattern | Likely cause |
| --- | --- |
| Spawns stop after minutes | Pool slot not released on one exit path |
| Frame time creeps up | Listeners or timers added per spawn and never removed |
| Orphan nodes grow per scene change | Nodes freed from the tree but still referenced |
| Spike every N seconds | GC or autosave on the main thread |
| Soak passes in editor, fails on device | Different timestep, memory limits or asset streaming |

## Limits

Deterministic proxies catch logic leaks, not GPU or memory bandwidth limits; confirm on the
lowest target device. Real-time soaks are expensive, so keep CI soaks short and run the long
ones nightly or before milestones.

## Done when

Each worst-case scenario has a soak with invariants, growth bounds and budgets, the soaks
pass for their full length on the target build, and the long soak result is recorded with
the build and device.
