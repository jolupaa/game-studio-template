#!/usr/bin/env python3
"""Exhaustive state search for softlocks and sequence breaks in a progression graph.

Reference fixture: rooms joined by passages that need nothing, an ability or a key.
Keys are consumed when a door opens. A state is (room, keys held, doors opened,
abilities, flags). The search enumerates every reachable state with normal play and
asks two questions of each one:

* softlock: is the goal still reachable from here? (A reachable state that cannot
  reach the goal is a softlock.)
* sequence break: was the goal reached without a flag the design marks as required?

The buggy map has one generic key and two locked doors, one of them optional, so
spending the key on the treasure room locks the player out of the boss. The fixed map
gives the boss door its own key. Everything is in memory and bounded by MAX_STATES.

    python3 scripts/softlock_search.py   # exit 0: softlock found in buggy map, none in fixed map
"""

from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass

MAX_STATES = 50_000


@dataclass(frozen=True)
class Passage:
    a: str
    b: str
    needs: str | None = None   # "key:<kind>" (consumed once), "ability:<name>" or None
    door: str | None = None    # id of the door, opened permanently once paid


def world(*, buggy: bool):
    boss_lock = "key:small" if buggy else "key:boss"
    passages = [
        Passage("hub", "cellar"),
        Passage("hub", "treasure", "key:small", "treasure-door"),
        Passage("hub", "ledge", "ability:double-jump"),
        Passage("cellar", "shrine"),
        Passage("hub", "boss", boss_lock, "boss-door"),
        Passage("boss", "goal"),
    ]
    pickups = {"cellar": ("key:small",), "shrine": ("ability:double-jump",)}
    if not buggy:
        pickups["ledge"] = ("key:boss",)
    else:
        pickups["ledge"] = ()
    required_flags = {"ability:double-jump"}  # the designer's intended gate before the goal
    return passages, pickups, required_flags


@dataclass(frozen=True)
class State:
    room: str
    keys: tuple[str, ...]          # sorted multiset of held keys
    doors: frozenset[str]
    flags: frozenset[str]          # abilities and visited pickup rooms


def collect(state: State, pickups) -> State:
    marker = f"picked:{state.room}"
    if marker in state.flags:
        return state
    keys, flags = list(state.keys), set(state.flags) | {marker}
    for item in pickups.get(state.room, ()):
        if item.startswith("key:"):
            keys.append(item)
        else:
            flags.add(item)
    return State(state.room, tuple(sorted(keys)), state.doors, frozenset(flags))


def moves(state: State, passages):
    for p in passages:
        for here, there in ((p.a, p.b), (p.b, p.a)):
            if state.room != here:
                continue
            keys, doors = list(state.keys), state.doors
            if p.needs and p.door not in doors:
                if p.needs.startswith("key:"):
                    if p.needs not in keys:
                        continue
                    keys.remove(p.needs)
                    doors = doors | {p.door}
                elif p.needs not in state.flags:
                    continue
            yield State(there, tuple(keys), doors, state.flags)


def explore(*, buggy: bool):
    passages, pickups, required = world(buggy=buggy)
    start = collect(State("hub", (), frozenset(), frozenset()), pickups)
    parent = {start: None}
    queue = deque([start])
    while queue:
        if len(parent) > MAX_STATES:
            raise RuntimeError("state budget exceeded: abstract the state further")
        state = queue.popleft()
        for nxt in moves(state, passages):
            nxt = collect(nxt, pickups)
            if nxt not in parent:
                parent[nxt] = state
                queue.append(nxt)
    # Reverse reachability: which states can still reach the goal?
    children = {s: set() for s in parent}
    for s in parent:
        for nxt in moves(s, passages):
            children[s].add(collect(nxt, pickups))
    alive = {s for s in parent if s.room == "goal"}
    changed = True
    while changed:
        changed = False
        for s, kids in children.items():
            if s not in alive and kids & alive:
                alive.add(s)
                changed = True
    softlocks = [s for s in parent if s not in alive]
    breaks = [s for s in parent if s.room == "goal" and not required <= s.flags]
    return parent, softlocks, breaks


def path_to(state, parent):
    rooms = []
    while state is not None:
        rooms.append(state.room)
        state = parent[state]
    return " -> ".join(reversed(rooms))


def main() -> int:
    parent, softlocks, breaks = explore(buggy=True)
    print(f"buggy map: {len(parent)} states, {len(softlocks)} softlocked, {len(breaks)} sequence breaks")
    if not softlocks:
        print("FAIL: the seeded softlock was not found")
        return 1
    worst = min(softlocks, key=lambda s: path_to(s, parent).count("->"))
    print(f"  shortest softlock route: {path_to(worst, parent)}")
    parent, softlocks, breaks = explore(buggy=False)
    print(f"fixed map: {len(parent)} states, {len(softlocks)} softlocked, {len(breaks)} sequence breaks")
    if softlocks or breaks:
        print("FAIL: the fixed map still softlocks or skips the required ability")
        return 1
    print("OK: softlock reproduced and absent after giving the boss door its own key")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--demo", action="store_true", help="run the built-in reference fixture (default)")
    parser.parse_args()
    raise SystemExit(main())
