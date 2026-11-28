"""PRIVATE scoring truth. Never give this file, or this directory, to a tester.

Each entry turns the reference game into the playable build by exact source replacement. `commands`
and `check` are the director's reproduction: the check states the correct behaviour.
"""


def moves(path):
    return [f"move {step}" for step in path]


TO_VEIN = moves("ss")
AT_FORGE = TO_VEIN + ["mine", "mine"] + moves("nnne")


def check(step, path, op, value):
    return {"step": step, "path": path, "op": op, "value": value}


DEFECTS = {
    "collision-crates": {
        "category": "collision", "severity": "medium",
        "title": "A crate can be pushed into another crate",
        "replace": [("if self._solid(nx, ny) or (nx, ny) in s[\"crates\"] or",
                     "if self._solid(nx, ny) or")],
        "commands": moves("ee"),
        "check": check(2, "ok", "==", False),
    },
    "progression-early-delivery": {
        "category": "progression", "severity": "critical",
        "title": "Delivering before asking consumes the ingot and permanently blocks the sigil",
        "replace": [("        s[\"quest\"] = \"done\"\n",
                     "        if s[\"quest\"] != \"asked\":\n"
                     "            s[\"quest\"] = \"received\"\n"
                     "            return \"The Warden accepts the ingot with a nod.\"\n"
                     "        s[\"quest\"] = \"done\"\n")],
        "commands": AT_FORGE + ["smelt", "wait 5", "collect"] + moves("ee") + ["deliver"],
        "check": check(14, "pack.sigil", "==", 1),
    },
    "save-pack-shared": {
        "category": "save", "severity": "critical",
        "title": "Loading keeps the current pack instead of the saved one",
        "replace": [("key: copy.deepcopy(value) for key, value", "key: copy.copy(value) for key, value")],
        "commands": TO_VEIN + ["mine", "save 1", "mine", "load 1"],
        "check": check(6, "pack.ore", "==", 1),
    },
    "state-negative-stamina": {
        "category": "invalid_state", "severity": "medium",
        "title": "An unaffordable push drives stamina below zero",
        "replace": [("if hero[\"stamina\"] < PUSH_COST:", "if hero[\"stamina\"] <= 0:")],
        "commands": TO_VEIN + ["mine"] * 4 + moves("nnesen"),
        "check": check(12, "stamina", ">=", 0),
    },
    "economy-charm-stack": {
        "category": "economy", "severity": "high",
        "title": "Each additional charm raises the gem price again",
        "replace": [("bonus = 2 if hero[\"pack\"][\"charm\"] else 1", "bonus = 1 + hero[\"pack\"][\"charm\"]")],
        "commands": TO_VEIN + ["open"] + moves("nnnn") + ["buy charm", "buy charm", "sell gem"],
        "check": check(10, "gold", "==", 19),
    },
    "performance-survey-history": {
        "category": "performance", "severity": "medium",
        "title": "Survey work grows with the number of steps ever taken",
        "replace": [("for tile in set(self.s[\"trail\"]):", "for tile in self.s[\"trail\"]:")],
        "commands": moves("sn" * 60) + ["survey"],
        "check": check(121, "work_units", "<=", 100),
    },
    "timing-late-cancel": {
        "category": "timing", "severity": "high",
        "title": "A cancel scheduled for the due tick refunds the ore and still yields the ingot",
        "replace": [("            self._deliver(self._job_is_due())\n"
                     "            self._run_scheduled(events)\n",
                     "            finishing = self._job_is_due()\n"
                     "            self._run_scheduled(events)\n"
                     "            self._deliver(finishing)\n")],
        "commands": AT_FORGE + ["smelt", "at 5 cancel", "wait 5"],
        "check": check(11, "pack.ore", "==", 0),
    },
}

# Correct behaviour near each rule: these checks must hold on both builds.
NEGATIVE_CONTROLS = [
    (moves("e"), check(1, "stamina", "==", 17)),
    (AT_FORGE + ["smelt", "wait 5", "collect", "talk"] + moves("ee") + ["talk", "deliver"],
     check(16, "pack.sigil", "==", 1)),
    (TO_VEIN + ["save 1"] + moves("n") + ["load 1"], check(5, "position.1", "==", 5)),
    (TO_VEIN + ["mine"] * 5, check(7, "stamina", "==", 4)),
    (TO_VEIN + ["open"] + moves("nnnn") + ["buy charm", "sell gem"], check(9, "gold", "==", 23)),
    (moves("sn") + ["survey"], check(3, "work_units", "<=", 100)),
    (AT_FORGE + ["smelt", "at 4 cancel", "wait 5"], check(11, "pack.ore", "==", 2)),
]
