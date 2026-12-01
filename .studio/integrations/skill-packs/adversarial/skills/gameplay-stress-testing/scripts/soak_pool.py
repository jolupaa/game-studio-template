#!/usr/bin/env python3
"""Deterministic soak of a pooled entity system with conservation and growth checks.

Reference fixture: a turret fires projectiles from a fixed-size pool every tick. A
projectile returns to the pool when its lifetime ends or when it hits a target. The
buggy system forgets to release projectiles that hit, so the pool drains during a long
session and spawning silently stops. The soak drives normal play for SOAK_TICKS and
checks, every tick:

* conservation: live + free == capacity (nothing leaks or duplicates);
* bound: live never exceeds spawn rate x lifetime, the steady-state maximum;
* work budget: per-tick operations stay under OPS_BUDGET (a deterministic stand-in for
  frame time, so the result does not depend on the machine).

    python3 scripts/soak_pool.py   # exit 0: leak found in buggy system, fixed system holds
"""

from __future__ import annotations

import argparse
import random

CAPACITY = 256
SPAWN_PER_TICK = 4
LIFETIME = 30
HIT_CHANCE = 0.05
SOAK_TICKS = 20_000
OPS_BUDGET = CAPACITY * 2
SEED = 1234


def soak(*, buggy: bool, white_box: bool = True, ticks: int = SOAK_TICKS, seed: int = SEED):
    """``white_box=False`` checks only what a player-facing probe can see (spawns, live count)."""
    rng = random.Random(seed)
    free = list(range(CAPACITY))
    live: dict[int, int] = {}  # slot -> remaining lifetime
    lost: set[int] = set()
    peak_ops = 0
    starved_ticks = 0
    for tick in range(ticks):
        ops = 0
        for _ in range(SPAWN_PER_TICK):
            ops += 1
            if not free:
                starved_ticks += 1
                if not white_box:
                    return f"tick {tick}: spawn refused, pool exhausted", peak_ops
                break
            live[free.pop()] = LIFETIME
        for slot in list(live):
            ops += 1
            live[slot] -= 1
            if live[slot] == 0:
                del live[slot]
                free.append(slot)
            elif rng.random() < HIT_CHANCE:
                del live[slot]
                if buggy:
                    lost.add(slot)  # defect: the hit path never returns the slot
                else:
                    free.append(slot)
        peak_ops = max(peak_ops, ops)
        if white_box and len(live) + len(free) != CAPACITY:
            return f"tick {tick}: conservation broken, {CAPACITY - len(live) - len(free)} slots leaked", peak_ops
        if len(live) > SPAWN_PER_TICK * LIFETIME:
            return f"tick {tick}: {len(live)} live exceeds steady-state bound", peak_ops
        if ops > OPS_BUDGET:
            return f"tick {tick}: {ops} operations exceed budget {OPS_BUDGET}", peak_ops
    if starved_ticks:
        return f"spawning starved on {starved_ticks} ticks", peak_ops
    return None, peak_ops


def main() -> int:
    problem, peak = soak(buggy=True)
    print(f"buggy pool: {problem} (peak ops {peak})")
    if not problem:
        print("FAIL: the soak missed the pool leak")
        return 1
    probe, _ = soak(buggy=True, white_box=False)
    print(f"buggy pool, black-box probe only: {probe}")
    if not probe:
        print("FAIL: the black-box soak never saw the pool run dry")
        return 1
    problem, peak = soak(buggy=False)
    print(f"fixed pool: {problem or f'{SOAK_TICKS} ticks clean'} (peak ops {peak})")
    if problem:
        print("FAIL: the fixed pool still breaks an invariant")
        return 1
    print("OK: leak caught on its first tick by the invariant and much later by the black-box probe; fixed pool holds")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--demo", action="store_true", help="run the built-in reference fixture (default)")
    parser.parse_args()
    raise SystemExit(main())
