#!/usr/bin/env python3
"""Defensive authority and ownership assertions on synthetic, local game-state records.

This is a unit test of the server-side intent handler, called as a plain function. It
opens no socket, sends no traffic and needs no running server. Each case pairs a
synthetic world record with an intent that a confused or out-of-date client could send
through the normal API, and states what the authoritative server must do with it.

The rules checked are the ones a defensive design review asks for:

  ownership   only the owner of an entity may move it or use its abilities
  bounds      a move is limited to MAX_SPEED x elapsed ticks, on walkable ground
  rate        an ability respects its server-side cooldown
  derivation  rewards and damage are computed by the server; client-supplied amounts
              in an intent are ignored
  write scope clients never write server-owned fields (hp, gold, owner)

The buggy handler trusts the intent; the fixed one validates it. The world is a dict.

    python3 scripts/authority_checks.py   # exit 0: buggy handler fails cases, fixed passes all
"""

from __future__ import annotations

import argparse
import copy

MAX_SPEED = 2          # tiles per tick
COOLDOWN = 5           # ticks
COIN_VALUE = 10
SERVER_FIELDS = {"hp", "gold", "owner"}


def world():
    return {
        "tick": 100,
        "entities": {
            "p1": {"owner": "peer-1", "pos": (0, 0), "hp": 100, "gold": 0, "last_cast": 0, "last_move": 99},
            "p2": {"owner": "peer-2", "pos": (5, 5), "hp": 100, "gold": 0, "last_cast": 98, "last_move": 99},
        },
        "coins": {"c1": (1, 0)},
        "walls": {(3, 0)},
    }


def handle(state, sender, intent, *, buggy: bool):
    """Apply one intent. Return "ok" or a rejection reason. Mutates ``state`` only on ok."""
    entity = state["entities"].get(intent.get("entity"))
    if entity is None:
        return "unknown entity"
    if not buggy and entity["owner"] != sender:
        return "not owner"
    kind = intent.get("kind")
    if kind == "move":
        x, y = intent["to"]
        ox, oy = entity["pos"]
        elapsed = state["tick"] - entity["last_move"]
        if not buggy and (max(abs(x - ox), abs(y - oy)) > MAX_SPEED * elapsed or (x, y) in state["walls"]):
            return "illegal move"
        entity["pos"], entity["last_move"] = (x, y), state["tick"]
        for coin, where in list(state["coins"].items()):
            if where == (x, y):
                del state["coins"][coin]
                entity["gold"] += intent.get("reward", COIN_VALUE) if buggy else COIN_VALUE
        return "ok"
    if kind == "cast":
        if not buggy and state["tick"] - entity["last_cast"] < COOLDOWN:
            return "on cooldown"
        entity["last_cast"] = state["tick"]
        return "ok"
    if kind == "set":
        if not buggy and set(intent["fields"]) & SERVER_FIELDS:
            return "server-owned field"
        entity.update(intent["fields"])
        return "ok"
    return "unknown intent"


# (name, sender, intent, expect, invariant on the resulting world)
CASES = [
    ("owner moves one tile", "peer-1", {"entity": "p1", "kind": "move", "to": (1, 0)}, "ok",
     lambda w: w["entities"]["p1"]["gold"] == COIN_VALUE),
    ("peer moves an entity it does not own", "peer-2", {"entity": "p1", "kind": "move", "to": (1, 0)}, "reject",
     lambda w: w["entities"]["p1"]["pos"] == (0, 0)),
    ("move longer than speed allows", "peer-1", {"entity": "p1", "kind": "move", "to": (9, 9)}, "reject",
     lambda w: w["entities"]["p1"]["pos"] == (0, 0)),
    ("move into a wall", "peer-1", {"entity": "p1", "kind": "move", "to": (3, 0)}, "reject",
     lambda w: w["entities"]["p1"]["pos"] == (0, 0)),
    ("stale client sends its own reward amount", "peer-1",
     {"entity": "p1", "kind": "move", "to": (1, 0), "reward": 500}, "ok",
     lambda w: w["entities"]["p1"]["gold"] == COIN_VALUE),
    ("cast during cooldown", "peer-2", {"entity": "p2", "kind": "cast"}, "reject",
     lambda w: w["entities"]["p2"]["last_cast"] == 98),
    ("client writes hp", "peer-1", {"entity": "p1", "kind": "set", "fields": {"hp": 999}}, "reject",
     lambda w: w["entities"]["p1"]["hp"] == 100),
    ("client writes a cosmetic field", "peer-1", {"entity": "p1", "kind": "set", "fields": {"emote": "wave"}}, "ok",
     lambda w: w["entities"]["p1"]["emote"] == "wave"),
]


def audit(*, buggy: bool):
    failures = []
    for name, sender, intent, expect, invariant in CASES:
        state = world()
        before = copy.deepcopy(state)
        result = handle(state, sender, intent, buggy=buggy)
        accepted = result == "ok"
        if accepted != (expect == "ok"):
            failures.append(f"{name}: got {result!r}, expected {expect}")
        elif not accepted and state != before:
            failures.append(f"{name}: rejected but the world changed")
        elif not invariant(state):
            failures.append(f"{name}: invariant broken")
    return failures


def main() -> int:
    buggy = audit(buggy=True)
    print(f"trusting handler: {len(buggy)}/{len(CASES)} cases fail")
    for failure in buggy:
        print(f"  {failure}")
    fixed = audit(buggy=False)
    print(f"validating handler: {len(fixed)}/{len(CASES)} cases fail {fixed}")
    if not buggy or fixed:
        print("FAIL: the authority cases do not separate the two handlers")
        return 1
    print("OK: ownership, bounds, rate, derivation and write scope are enforced server-side")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--demo", action="store_true", help="run the built-in reference fixture (default)")
    parser.parse_args()
    raise SystemExit(main())
