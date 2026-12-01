---
name: physics-and-collision-testing
description: >
  Tests your game's physics and collision for tunnelling, clipping into geometry,
  missed triggers, corner and seam snags, jitter at rest and timestep-dependent behavior,
  with deterministic parameter sweeps over speed, timestep, thickness and approach angle
  run headless in the engine. Use when fast objects pass through walls, players clip
  through corners, triggers fire twice or not at all, behavior changes with frame rate,
  or before locking movement speeds. Builds on physics-tuning for the fixes. Not for
  tuning game feel by itself (game-feel) or performance profiling (performance-optimization).
---

# Physics and Collision Testing

Physics bugs hide in the parameter space: they appear only above some speed, below some
wall thickness, at some frame rate, or at one corner. Map that space with a sweep instead
of hoping a playtester hits it.

## Standalone use

Run `python3 scripts/tunnel_sweep.py --demo` from this skill’s directory for the standalone fixture.
Named engine and design skills are optional, separate installs. The fixture runs with Python alone.

## Procedure

1. **Name the invariants:** bodies never end inside or beyond solid geometry; a trigger
   fires exactly once per entry; a body at rest stays at rest (displacement under epsilon
   over N steps); outcomes match at 30, 60 and 120 Hz within tolerance.
2. **Pin determinism.** Step physics manually with a fixed timestep, seed anything random
   and reset the scene between runs. Without this, a sweep result is not reproducible.
3. **Choose the grid.** Typical axes: speed (up to 1.5x the fastest designed speed),
   timestep, collider thickness, approach angle (0 to 90 degrees), spawn offset within one
   step. Keep the grid to a few thousand runs so it fits in CI.
4. **Sweep and record the boundary.** For each cell, record pass or fail and the lowest
   failing speed. Compare with the analytic bound: tunnelling becomes possible when
   `speed * dt > thickness + radius`. `scripts/tunnel_sweep.py` is a runnable reference
   that maps the boundary for discrete steps and shows swept collision closes it.
5. **Probe corners and seams.** Slide a body along tiled colliders and into inside and
   outside corners at shallow angles; assert no vertical pop or stop at tile seams.
6. **Fix with `physics-tuning`** (CCD, thicker colliders, merged tile collision, substeps,
   speed caps), then rerun the same grid.
7. **Commit the sweep** as a test with its grid and thresholds.

## Engine tools

- **Godot:** set `Engine.physics_ticks_per_second`; `RigidBody2D/3D.continuous_cd`; query
  with `PhysicsDirectSpaceState2D.cast_motion()` and `intersect_shape()`; for kinematic
  bodies `move_and_collide(motion, true)` tests without moving. See `godot-physics`.
- **Unity:** `Physics.simulationMode = SimulationMode.Script` and `Physics.Simulate(dt)` in an
  EditMode or PlayMode test; `Rigidbody.collisionDetectionMode = ContinuousDynamic`;
  `Physics.ComputePenetration` and `Rigidbody.SweepTest` for assertions. See `unity-physics`.
- **Unreal:** Functional Tests or Automation Specs with fixed delta (`-benchmark -fps=60`),
  `UPrimitiveComponent::BodyInstance.bUseCCD`, substepping in Project Settings > Physics,
  `UWorld::SweepSingleByChannel` and `OverlapMultiByChannel` for assertions.

## Verification

The broken configuration fails at the cells the analytic bound predicts, the fixed
configuration passes the whole grid, and the sweep is reproducible run to run.

## Failure patterns

| Pattern | Likely cause |
| --- | --- |
| Fails only at low frame rate | Variable timestep in gameplay code; move to fixed step |
| Fails above one speed at all angles | Tunnelling; CCD or thicker collider |
| Stops or pops at tile seams | Separate tile colliders; merge or use one-way edges |
| Trigger fires twice | Body re-enters across steps or has two shapes; debounce by body ID |
| Sweep flakes between runs | Non-deterministic stepping or scene not reset |

## Limits

A sweep checks the axes you chose; it says nothing outside the grid. Engine solvers are not
bit-deterministic across platforms, so cross-platform results need tolerances.

## Done when

Every invariant has a sweep, the failure boundary is recorded before the fix, the full grid
passes after it, and the sweep runs as a test with its grid committed.
