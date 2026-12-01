#!/usr/bin/env python3
"""Seeded fuzzing of valid controller input sequences, with replay and minimization.

Game fuzzing here means: drive the real rules with long random sequences drawn only from
the actions a player can press, check invariants after every tick, and turn any failure
into a short, replayable input file. It never feeds malformed bytes to a parser.

Reference fixture: a grid room bounded by walls with a one-tile ceiling over a low
corridor. Moves check the target cell. The buggy jump moves two cells up and checks only
the landing cell, so jumping under the thin ceiling lands in the sealed void above it.
Invariant: the player only ever stands on a cell the level designer marked walkable.

    python3 scripts/input_fuzz.py   # exit 0: bug found, minimized and replayed; fix passes

Budgets: EPISODES x STEPS ticks per campaign, fixed seeds, all in memory.
"""

from __future__ import annotations

import argparse
import random

ACTIONS = ("left", "right", "jump", "wait")
EPISODES = 200
STEPS = 60
SEED = 7
LEVEL = [
    "##########",
    "#........#",   # y=1: open upper room
    "#........#",
    "#####.####",   # y=3: thin ceiling with one shaft at x=5
    "#####.#vv#",   # y=4: sealed void (not walkable) above the corridor's east end
    "#####.####",
    "#........#",   # y=6: low corridor where the player starts
    "##########",
]
START = (1, 6)


def solid(x, y):
    return LEVEL[y][x] == "#"


def walkable(x, y):
    return LEVEL[y][x] == "."


def step(pos, action, *, buggy: bool):
    x, y = pos
    if action in ("left", "right"):
        nx = x + (1 if action == "right" else -1)
        return (nx, y) if not solid(nx, y) else pos
    if action == "jump":
        if buggy:
            return (x, y - 2) if not solid(x, y - 2) else pos  # defect: skips the cell in between
        if not solid(x, y - 1) and not solid(x, y - 2):
            return (x, y - 2)
        if not solid(x, y - 1):
            return (x, y - 1)
    return pos


def replay(actions, *, buggy: bool):
    """Return (tick, position) of the first invariant failure, or None."""
    pos = START
    for tick, action in enumerate(actions):
        pos = step(pos, action, buggy=buggy)
        if not walkable(*pos):
            return tick, pos
    return None


def ddmin(actions, fails):
    """Delta debugging: the smallest subsequence (1-minimal) that still fails."""
    n = 2
    while len(actions) >= 2:
        chunk = max(1, len(actions) // n)
        subsets = [actions[i:i + chunk] for i in range(0, len(actions), chunk)]
        reduced = False
        for i in range(len(subsets)):
            complement = [a for j, s in enumerate(subsets) if j != i for a in s]
            if complement and fails(complement):
                actions, n, reduced = complement, max(n - 1, 2), True
                break
        if not reduced:
            if n >= len(actions):
                break
            n = min(len(actions), n * 2)
    return actions


def campaign(*, buggy: bool, seed: int = SEED):
    rng = random.Random(seed)
    for episode in range(EPISODES):
        actions = [rng.choice(ACTIONS) for _ in range(STEPS)]
        failure = replay(actions, buggy=buggy)
        if failure:
            tick, _ = failure
            prefix = actions[: tick + 1]
            minimal = ddmin(prefix, lambda seq: replay(seq, buggy=buggy) is not None)
            return episode, minimal, replay(minimal, buggy=buggy)
    return None


def main() -> int:
    found = campaign(buggy=True)
    if not found:
        print("FAIL: the campaign missed the ceiling clip")
        return 1
    episode, minimal, failure = found
    print(f"buggy jump: episode {episode} of seed {SEED} left the walkable area")
    print(f"  minimized replay ({len(minimal)} inputs): {' '.join(minimal)} -> ends at {failure[1]}")
    if replay(minimal, buggy=True) != failure:
        print("FAIL: the minimized replay is not deterministic")
        return 1
    clean = campaign(buggy=False)
    print(f"fixed jump: {EPISODES * STEPS} ticks, failure={clean}")
    if clean:
        print("FAIL: the fixed jump still clips")
        return 1
    print("OK: clip found, minimized to a deterministic replay, and absent after the fix")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--demo", action="store_true", help="run the built-in reference fixture (default)")
    parser.parse_args()
    raise SystemExit(main())
