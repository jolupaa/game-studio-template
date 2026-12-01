#!/usr/bin/env python3
"""Parameter sweep that finds tunnelling and checks a swept-collision fix.

Reference fixture: a point body moves along x toward a wall occupying
[WALL_X, WALL_X + thickness]. The discrete integrator only tests overlap at the end
of each step, so a fast body jumps over a thin wall. The swept integrator tests the
segment travelled during the step. The sweep covers speed x timestep x wall thickness
and is deterministic, in-memory and bounded (GRID is a few thousand runs).

    python3 scripts/tunnel_sweep.py   # exit 0: discrete tunnels, swept never does

The analytic threshold is speed * dt > thickness (plus the body radius in a real
engine). The report prints the first failing speed per (dt, thickness) so you can
compare it with that bound and with your engine's real CCD settings.
"""

from __future__ import annotations

import argparse

WALL_X = 10.0
START_X = 0.0
MAX_STEPS = 2_000
SPEEDS = [float(v) for v in range(5, 400, 5)]          # units per second
TIMESTEPS = (1 / 30, 1 / 60, 1 / 120)                   # seconds
THICKNESSES = (0.05, 0.25, 1.0)                         # units


def simulate(speed: float, dt: float, thickness: float, *, swept: bool) -> float:
    """Return the final x. The body stops at the near face when it hits the wall."""
    x = START_X
    far = WALL_X + thickness
    for _ in range(MAX_STEPS):
        nxt = x + speed * dt
        if swept:
            if x <= WALL_X <= nxt or x <= far <= nxt or WALL_X <= nxt <= far:
                return WALL_X
        elif WALL_X <= nxt <= far:
            return WALL_X
        x = nxt
        if x > far + speed:  # well past the wall: stop early, the outcome is decided
            break
    return x


def sweep(*, swept: bool):
    failures = {}
    runs = 0
    for dt in TIMESTEPS:
        for thickness in THICKNESSES:
            for speed in SPEEDS:
                runs += 1
                if simulate(speed, dt, thickness, swept=swept) > WALL_X + thickness:
                    failures.setdefault((dt, thickness), speed)  # first (lowest) failing speed
    return failures, runs


def main() -> int:
    failures, runs = sweep(swept=False)
    print(f"discrete: {runs} runs, {len(failures)} (dt, thickness) cells tunnel")
    for (dt, thickness), speed in sorted(failures.items()):
        print(f"  dt=1/{round(1 / dt)} thickness={thickness}: tunnels from speed {speed:g} "
              f"(possible above thickness/dt = {thickness / dt:g})")
    if not failures:
        print("FAIL: the sweep did not reproduce tunnelling")
        return 1
    clean, runs = sweep(swept=True)
    print(f"swept: {runs} runs, {len(clean)} cells tunnel")
    if clean:
        print("FAIL: swept collision still tunnels")
        return 1
    print("OK: tunnelling mapped for discrete steps and absent with swept collision")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--demo", action="store_true", help="run the built-in reference fixture (default)")
    parser.parse_args()
    raise SystemExit(main())
