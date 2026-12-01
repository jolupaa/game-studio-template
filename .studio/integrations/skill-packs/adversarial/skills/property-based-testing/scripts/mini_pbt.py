#!/usr/bin/env python3
"""A dependency-free property runner with shrinking, applied to a stacking inventory.

Use Hypothesis (Python), fast-check (JS/TS), FsCheck or CsCheck (C#), proptest (Rust)
or rapid (Go) when the project already has one. This file shows the same loop with the
standard library only, so it also documents what those libraries do for you:

1. generate a bounded list of normal inventory operations from a seed;
2. run them against the model and check the properties after every operation;
3. on failure, shrink: delete chunks of operations, then lower quantities, keeping
   only changes that still fail, until nothing smaller fails;
4. print the seed and the minimal counterexample so the test can pin it.

Properties of a stacking inventory (max STACK per slot, SLOTS slots):
  conservation  items held == added - removed - rejected (nothing appears or vanishes)
  stack bound   every slot holds 1..STACK items of one kind
  capacity      a rejected add only happens when the items really do not fit

The buggy ``add`` fills the last stack and silently drops the overflow instead of
opening a new slot. Budgets are fixed: EXAMPLES runs of up to MAX_OPS operations.

    python3 scripts/mini_pbt.py   # exit 0: bug found and shrunk; fixed model passes
"""

from __future__ import annotations

import argparse
import random

STACK = 10
SLOTS = 4
KINDS = ("potion", "arrow")
EXAMPLES = 300
MAX_OPS = 12
SEED = 20261128


class Inventory:
    def __init__(self, *, buggy: bool):
        self.slots: list[list] = []  # [kind, count]
        self.buggy = buggy

    def add(self, kind: str, qty: int) -> int:
        """Add up to qty; return how many were rejected for lack of room."""
        for slot in self.slots:
            if slot[0] == kind and slot[1] < STACK:
                room = STACK - slot[1]
                moved = min(room, qty)
                slot[1] += moved
                qty -= moved
                if self.buggy:
                    return 0  # defect: overflow past this stack is dropped
                if qty == 0:
                    return 0
        while qty and len(self.slots) < SLOTS:
            moved = min(STACK, qty)
            self.slots.append([kind, moved])
            qty -= moved
        return qty

    def remove(self, kind: str, qty: int) -> int:
        taken = 0
        for slot in reversed(self.slots):
            if slot[0] == kind and taken < qty:
                moved = min(slot[1], qty - taken)
                slot[1] -= moved
                taken += moved
        self.slots = [s for s in self.slots if s[1] > 0]
        return taken

    def count(self, kind: str) -> int:
        return sum(s[1] for s in self.slots if s[0] == kind)


def generate(rng: random.Random):
    return [(rng.choice(("add", "add", "remove")), rng.choice(KINDS), rng.randint(1, 15))
            for _ in range(rng.randint(1, MAX_OPS))]


def check(ops, *, buggy: bool) -> str | None:
    inv = Inventory(buggy=buggy)
    expected = {k: 0 for k in KINDS}
    for index, (op, kind, qty) in enumerate(ops):
        free_before = sum(STACK - s[1] for s in inv.slots if s[0] == kind) + (SLOTS - len(inv.slots)) * STACK
        if op == "add":
            rejected = inv.add(kind, qty)
            expected[kind] += qty - rejected
            if rejected and qty <= free_before:
                return f"op {index}: rejected {rejected} although {free_before} fit"
        else:
            expected[kind] -= inv.remove(kind, qty)
        for k in KINDS:
            if inv.count(k) != expected[k]:
                return f"op {index}: holds {inv.count(k)} {k}, expected {expected[k]}"
        if any(not 1 <= s[1] <= STACK for s in inv.slots) or len(inv.slots) > SLOTS:
            return f"op {index}: stack or slot bound broken {inv.slots}"
    return None


def shrink(ops, *, buggy: bool):
    current = list(ops)
    improved = True
    while improved:
        improved = False
        size = len(current) // 2 or 1
        while size >= 1:  # delete chunks, largest first
            for start in range(0, len(current), size):
                candidate = current[:start] + current[start + size:]
                if candidate and check(candidate, buggy=buggy):
                    current, improved = candidate, True
                    break
            else:
                size //= 2
                continue
            break
        for i, (op, kind, qty) in enumerate(current):  # lower quantities
            for smaller in range(1, qty):
                candidate = current[:i] + [(op, kind, smaller)] + current[i + 1:]
                if check(candidate, buggy=buggy):
                    current, improved = candidate, True
                    break
    return current


def run(*, buggy: bool, seed: int = SEED):
    rng = random.Random(seed)
    for example in range(EXAMPLES):
        ops = generate(rng)
        if check(ops, buggy=buggy):
            return example, ops, shrink(ops, buggy=buggy)
    return None


def main() -> int:
    found = run(buggy=True)
    if not found:
        print("FAIL: no counterexample for the seeded overflow bug")
        return 1
    example, original, minimal = found
    print(f"buggy inventory: falsified on example {example} (seed {SEED})")
    print(f"  original ({len(original)} ops): {original}")
    print(f"  shrunk   ({len(minimal)} ops): {minimal}")
    print(f"  reason: {check(minimal, buggy=True)}")
    clean = run(buggy=False)
    print(f"fixed inventory: {'passes ' + str(EXAMPLES) + ' examples' if clean is None else clean}")
    if clean is not None:
        print("FAIL: the fixed inventory still falsifies a property")
        return 1
    print("OK: counterexample shrunk to a pinned regression; fixed model holds")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--demo", action="store_true", help="run the built-in reference fixture (default)")
    parser.parse_args()
    raise SystemExit(main())
