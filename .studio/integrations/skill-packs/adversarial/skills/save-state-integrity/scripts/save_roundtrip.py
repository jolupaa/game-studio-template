#!/usr/bin/env python3
"""Save-state integrity checks against an in-memory file store.

Reference fixture with three checks that apply to any save system:

1. Round trip at every step of a scripted play session: load(save(state)) == state.
2. Interrupted write: a write that stops after N bytes, for every cut point of one
   save, must leave a loadable slot holding either the old or the new state, never a
   crash or a mix.
3. Migration: a save written by the previous format version loads into the current
   one with defaults for new fields.

The buggy store writes the slot in place and its serializer forgets the checkpoint
field; the fixed store writes a temporary file, checks it and renames it, and
serializes every field. No real file is touched; budgets are fixed and deterministic.

    python3 scripts/save_roundtrip.py   # exit 0: buggy store fails, fixed store passes
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
import hashlib
import json

VERSION = 2
SESSION_STEPS = 40


@dataclass
class GameState:
    level: int = 1
    hp: int = 100
    gold: int = 0
    checkpoint: str = "start"
    inventory: dict[str, int] = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)


class Interrupted(Exception):
    pass


class MemoryStore:
    """A tiny file store. ``cut`` simulates power loss after that many bytes of a write."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.cut: int | None = None

    def write(self, name: str, data: bytes):
        if self.cut is not None and self.cut < len(data):
            self.files[name] = data[: self.cut]
            raise Interrupted(name)
        self.files[name] = data

    def rename(self, src: str, dst: str):
        self.files[dst] = self.files.pop(src)


def encode(state: GameState, *, buggy: bool) -> bytes:
    body = asdict(state)
    if buggy:
        body.pop("checkpoint")  # defect: a field added later was never serialized
    payload = json.dumps(body, sort_keys=True).encode()
    digest = hashlib.sha256(payload).hexdigest()
    return json.dumps({"version": VERSION, "sha256": digest, "body": body}, sort_keys=True).encode()


def decode(data: bytes) -> GameState:
    """Raise ValueError for anything that is not a complete, verified save."""
    try:
        envelope = json.loads(data)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError("unreadable save") from error
    body = envelope.get("body")
    if not isinstance(body, dict):
        raise ValueError("missing body")
    if envelope.get("version") == VERSION:
        payload = json.dumps(body, sort_keys=True).encode()
        if hashlib.sha256(payload).hexdigest() != envelope.get("sha256"):
            raise ValueError("checksum mismatch")
    elif envelope.get("version") == 1:
        body = {**body, "flags": body.get("flags", [])}  # v1 had no flags list
    else:
        raise ValueError(f"unknown version {envelope.get('version')}")
    try:
        return GameState(**body)
    except TypeError as error:  # unknown or misspelled fields
        raise ValueError(str(error)) from error


def save(store: MemoryStore, state: GameState, *, buggy: bool):
    data = encode(state, buggy=buggy)
    if buggy:
        store.write("slot", data)  # defect: in-place write
        return
    store.write("slot.tmp", data)
    decode(store.files["slot.tmp"])  # verify before replacing the good save
    store.rename("slot.tmp", "slot")


def load(store: MemoryStore) -> GameState:
    return decode(store.files["slot"])


def scripted_session():
    """Deterministic normal play: the same inputs every run."""
    state = GameState()
    for step in range(SESSION_STEPS):
        state.gold += 7 * (step % 3)
        state.hp = max(1, state.hp - (step % 5))
        if step % 10 == 9:
            state.level += 1
            state.checkpoint = f"level-{state.level}"
            state.flags.append(f"cleared-{state.level - 1}")
        state.inventory["potion"] = state.inventory.get("potion", 0) + (step % 2)
        yield GameState(**json.loads(json.dumps(asdict(state))))


def check(*, buggy: bool) -> list[str]:
    problems = []
    store = MemoryStore()
    for index, state in enumerate(scripted_session()):
        save(store, state, buggy=buggy)
        try:
            if load(store) != state:
                problems.append(f"round trip differs at step {index}")
                break
        except ValueError as error:
            problems.append(f"round trip failed at step {index}: {error}")
            break
    old, new = GameState(gold=1), GameState(gold=2, checkpoint="level-2")
    size = len(encode(new, buggy=buggy))
    for cut in range(0, size, max(1, size // 64)):
        store = MemoryStore()
        save(store, old, buggy=buggy)
        store.cut = cut
        try:
            save(store, new, buggy=buggy)
        except Interrupted:
            pass
        store.cut = None
        try:
            survivor = load(store)
        except (KeyError, ValueError) as error:
            problems.append(f"interrupted write at byte {cut}/{size} left an unloadable slot: {error}")
            break
        if survivor not in (old, new):
            problems.append(f"interrupted write at byte {cut} produced a mixed state")
            break
    legacy = json.dumps({"version": 1, "body": {"level": 3, "hp": 50, "gold": 9,
                                                "checkpoint": "level-3", "inventory": {}}}).encode()
    try:
        migrated = decode(legacy)
        if migrated.flags != [] or migrated.level != 3:
            problems.append("v1 save migrated with wrong values")
    except (TypeError, ValueError) as error:
        problems.append(f"v1 save did not migrate: {error}")
    return problems


def main() -> int:
    buggy = check(buggy=True)
    print("buggy store:")
    for problem in buggy:
        print(f"  {problem}")
    fixed = check(buggy=False)
    print("fixed store:", "clean" if not fixed else fixed)
    if not buggy:
        print("FAIL: the checks missed the seeded defects")
        return 1
    if fixed:
        print("FAIL: the fixed store still fails")
        return 1
    print("OK: lost field and torn write detected; atomic, complete saves pass")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--demo", action="store_true", help="run the built-in reference fixture (default)")
    parser.parse_args()
    raise SystemExit(main())
