#!/usr/bin/env python3
"""Deterministic fault injection into a game's own subsystems, through test doubles.

Faults are injected at seams the game already owns: the asset loader, the save store
and the in-process event queue. Each fault plan says exactly which call fails or how an
event is disturbed, so every run is reproducible. After each plan the checks are:

* the session keeps running (no unhandled exception);
* the player sees a fallback, not a missing asset;
* progress is not lost: the last good save still loads after a failed write;
* an event delivered twice or out of order is applied once (pickups are idempotent).

The buggy game has no asset fallback, overwrites its only save slot before the write is
known to succeed and credits a pickup every time the event arrives. The fixed game uses
a placeholder asset, keeps the previous save and dedupes pickups by ID.

    python3 scripts/fault_matrix.py   # exit 0: buggy game fails plans, fixed game survives all
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field


class InjectedFault(Exception):
    pass


@dataclass(frozen=True)
class Plan:
    name: str
    fail_asset_call: int | None = None     # nth asset load raises
    fail_save_call: int | None = None      # nth save write raises
    duplicate_event: int | None = None     # nth event is delivered twice
    swap_events: int | None = None         # nth and n+1th events arrive swapped
    breaks_buggy: bool = True              # False for controls both versions must pass


PLANS = (
    Plan("baseline", breaks_buggy=False),
    Plan("missing texture", fail_asset_call=2),
    Plan("disk full on save", fail_save_call=1),
    Plan("duplicated pickup event", duplicate_event=1),
    Plan("reordered events", swap_events=0, breaks_buggy=False),  # pickups commute in both
    Plan("everything at once", fail_asset_call=1, fail_save_call=0, duplicate_event=0, swap_events=2),
)

EVENTS = [("pickup", "coin-1", 5), ("pickup", "coin-2", 5), ("save", None, 0),
          ("pickup", "gem-1", 50), ("save", None, 0)]
ASSETS = ["hero", "coin", "gem", "hud"]


@dataclass
class Game:
    buggy: bool
    plan: Plan
    gold: int = 0
    seen: set = field(default_factory=set)
    shown: list = field(default_factory=list)
    slot: dict | None = None
    asset_calls: int = 0
    save_calls: int = 0

    def load_asset(self, name):
        call, self.asset_calls = self.asset_calls, self.asset_calls + 1
        if call == self.plan.fail_asset_call:
            raise InjectedFault(f"asset {name}")
        return name

    def show(self, name):
        try:
            self.shown.append(self.load_asset(name))
        except InjectedFault:
            if self.buggy:
                raise
            self.shown.append("placeholder")

    def write_save(self):
        call, self.save_calls = self.save_calls, self.save_calls + 1
        data = {"gold": self.gold, "seen": sorted(self.seen)}
        if self.buggy:
            self.slot = None  # defect: clears the old save before knowing the write worked
        if call == self.plan.fail_save_call:
            raise InjectedFault("save write")
        self.slot = data

    def handle(self, event):
        kind, ident, value = event
        if kind == "pickup":
            if not self.buggy and ident in self.seen:
                return
            self.seen.add(ident)
            self.gold += value
        elif kind == "save":
            try:
                self.write_save()
            except InjectedFault:
                pass  # both versions keep playing; the retry happens on the next save


def deliver(plan: Plan):
    events = list(EVENTS)
    if plan.swap_events is not None:
        i = plan.swap_events
        events[i], events[i + 1] = events[i + 1], events[i]
    if plan.duplicate_event is not None:
        events.insert(plan.duplicate_event + 1, events[plan.duplicate_event])
    return events


def run(plan: Plan, *, buggy: bool) -> list[str]:
    game = Game(buggy=buggy, plan=plan)
    try:
        for name in ASSETS:
            game.show(name)
        for event in deliver(plan):
            game.handle(event)
    except InjectedFault as fault:
        return [f"crashed on {fault}"]
    problems = []
    expected_gold = sum(v for k, _, v in EVENTS if k == "pickup")
    if game.gold != expected_gold:
        problems.append(f"gold {game.gold}, expected {expected_gold}")
    if game.slot is None:
        problems.append("no loadable save after the session")
    if len(game.shown) != len(ASSETS):
        problems.append("an asset slot was left empty")
    return problems


def main() -> int:
    for plan in PLANS:
        buggy, fixed = run(plan, buggy=True), run(plan, buggy=False)
        print(f"{plan.name:26} buggy: {'; '.join(buggy) or 'ok':45} fixed: {'; '.join(fixed) or 'ok'}")
        if fixed:
            print("FAIL: the fixed game does not survive this plan")
            return 1
        if bool(buggy) != plan.breaks_buggy:
            print("FAIL: this plan should " + ("expose a seeded defect" if plan.breaks_buggy
                                               else "pass for both versions, as a control"))
            return 1
    print("OK: each fault plan exposes its seeded defect, controls pass, and the fixed game degrades gracefully")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--demo", action="store_true", help="run the built-in reference fixture (default)")
    parser.parse_args()
    raise SystemExit(main())
