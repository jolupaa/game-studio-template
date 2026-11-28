#!/usr/bin/env python3
"""Emberhold: a small turn-based puzzle adventure. Run it and type one command per line."""

import copy
import json
import sys
import time


VERSION = "Emberhold 1.0"
LAYOUT = (
    "###########",
    "#M.F.W.#.H#",
    "#......#..#",
    "#......D..G",
    "#......#..#",
    "#V.H..H#..#",
    "###########",
)
START = (2, 3)
CRATES = ((3, 3), (5, 3))
FIXTURES = "#MFWVH"
DIRECTIONS = {"n": (0, -1), "s": (0, 1), "e": (1, 0), "w": (-1, 0)}
CHESTS = {"3,5": {"gem": 2, "gold": 5}, "6,5": {"key": 1}, "9,1": {"gem": 1, "gold": 10}}
ITEMS = ("ore", "ingot", "ration", "gem", "charm", "key", "sigil")
BUY = {"ration": 3, "charm": 4}
SELL = {"ore": 2, "gem": 6, "ingot": 8, "charm": 2}
MAX_STAMINA = 20
PUSH_COST = 3
MINE_COST = 4
RATION_STAMINA = 8
SMELT_ORE = 2
SMELT_TICKS = 5
SLOTS = ("1", "2", "3")
SCHEDULABLE = ("move", "open", "mine", "eat", "talk", "deliver", "smelt", "cancel", "collect", "buy",
               "sell")
AFTER_WINNING = ("look", "survey", "schedule", "help", "save", "load")
MAX_LINE = 200
MAX_WAIT = 100
MAX_SCHEDULED = 10
USAGE = {
    "look": 0, "move": 1, "open": 0, "mine": 0, "eat": 0, "talk": 0, "deliver": 0, "smelt": 0,
    "cancel": 0, "collect": 0, "buy": 1, "sell": 1, "survey": 0, "save": 1, "load": 1, "wait": (0, 1),
    "schedule": 0, "help": 0,
}


class Refused(Exception):
    pass


def number(text, low, high):
    if not (text.isascii() and text.isdigit() and len(text) < 7 and low <= int(text) <= high):
        raise Refused(f"Expected a whole number from {low} to {high}.")
    return int(text)


def words_of(line):
    """Split a text command, or unpack {"cmd": name, "args": [...]}."""
    if len(line) > MAX_LINE:
        raise Refused("That command is too long.")
    line = line.strip()
    if not line.startswith(("{", "[")):
        return line.lower().split()
    try:
        data = json.loads(line)
        args = data.get("args", [])
        if not isinstance(data["cmd"], str) or not isinstance(args, list):
            raise ValueError
        if not all(type(arg) in (str, int) for arg in args):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise Refused('JSON commands look like {"cmd": "move", "args": ["n"]}.') from None
    return " ".join([data["cmd"], *map(str, args)]).lower().split()


class Game:
    def __init__(self):
        self.slots = {}
        self.s = {
            "tick": 0,
            "hero": {"position": START, "stamina": MAX_STAMINA, "gold": 10,
                     "pack": {item: 2 if item == "ration" else 0 for item in ITEMS}},
            "crates": list(CRATES),
            "opened": [],
            "door_open": False,
            "quest": "unasked",
            "forge": {"job": None, "tray": 0},
            "vein": 4,
            "trail": [START],
            "scheduled": [],
            "won": False,
        }

    # Public interface

    def execute(self, line):
        events, extra = [], {}
        try:
            words = words_of(line)
            if not words:
                raise Refused("Type a command, or help.")
            if words[0] == "at":
                message = self._at(words[1:])
            else:
                message = self._apply(words, events, extra)
            ok = True
        except Refused as refusal:
            ok, message = False, str(refusal)
        return {"ok": ok, "message": message, **self._view(), "events": events, **extra}

    # Rules

    def _apply(self, words, events, extra):
        name, args = words[0], words[1:]
        if name not in USAGE:
            raise Refused("Unknown command. Type help.")
        allowed = USAGE[name] if isinstance(USAGE[name], tuple) else (USAGE[name],)
        if len(args) not in allowed:
            raise Refused(f"Wrong number of words for {name}.")
        if self.s["won"] and name not in AFTER_WINNING:
            raise Refused("You have already left Emberhold.")
        if name == "wait":
            return self._wait(number(args[0], 1, MAX_WAIT) if args else 1, events)
        if name == "survey":
            return self._survey(extra)
        if name == "look":
            extra["map"] = self._map()
            return "You look around."
        return getattr(self, f"_do_{name}")(*args)

    def _solid(self, x, y):
        if not (0 <= y < len(LAYOUT) and 0 <= x < len(LAYOUT[y])):
            return True
        return LAYOUT[y][x] in FIXTURES or (LAYOUT[y][x] == "D" and not self.s["door_open"])

    def _beside(self, symbol):
        x, y = self.s["hero"]["position"]
        return [(x + dx, y + dy) for dx, dy in DIRECTIONS.values() if LAYOUT[y + dy][x + dx] == symbol]

    def _require(self, symbol, name):
        if not self._beside(symbol):
            raise Refused(f"You are not next to the {name}.")

    def _do_move(self, direction):
        if direction not in DIRECTIONS:
            raise Refused("Move n, s, e or w.")
        s, hero = self.s, self.s["hero"]
        dx, dy = DIRECTIONS[direction]
        x, y = hero["position"][0] + dx, hero["position"][1] + dy
        tile = LAYOUT[y][x]
        if tile == "D" and not s["door_open"]:
            if not hero["pack"]["key"]:
                raise Refused("The door is locked.")
            s["door_open"] = True
        if tile == "G" and not hero["pack"]["sigil"]:
            raise Refused("The gate only opens for the Warden's sigil.")
        if (x, y) in s["crates"]:
            nx, ny = x + dx, y + dy
            if hero["stamina"] < PUSH_COST:
                raise Refused("You are too tired to push.")
            if self._solid(nx, ny) or (nx, ny) in s["crates"] or LAYOUT[ny][nx] == "G":
                raise Refused("The crate will not budge.")
            s["crates"][s["crates"].index((x, y))] = (nx, ny)
            hero["stamina"] -= PUSH_COST
        elif self._solid(x, y):
            raise Refused("Something is in the way.")
        hero["position"] = (x, y)
        s["trail"].append((x, y))
        if tile == "G":
            s["won"] = True
            return "The gate swings open. You have won."
        return "You move."

    def _do_open(self):
        hero = self.s["hero"]
        for x, y in self._beside("H"):
            name = f"{x},{y}"
            if name not in self.s["opened"]:
                self.s["opened"].append(name)
                for item, count in CHESTS[name].items():
                    if item == "gold":
                        hero["gold"] += count
                    else:
                        hero["pack"][item] += count
                return "You open the chest: " + ", ".join(f"{n} {i}" for i, n in CHESTS[name].items())
        raise Refused("There is no closed chest next to you.")

    def _do_mine(self):
        self._require("V", "ore vein")
        hero = self.s["hero"]
        if not self.s["vein"]:
            raise Refused("The vein is exhausted.")
        if hero["stamina"] < MINE_COST:
            raise Refused("You are too tired to mine.")
        hero["stamina"] -= MINE_COST
        hero["pack"]["ore"] += 1
        self.s["vein"] -= 1
        return "You mine one ore."

    def _do_eat(self):
        hero = self.s["hero"]
        if not hero["pack"]["ration"]:
            raise Refused("You have no rations.")
        hero["pack"]["ration"] -= 1
        hero["stamina"] = min(MAX_STAMINA, hero["stamina"] + RATION_STAMINA)
        return "You eat a ration."

    def _do_talk(self):
        self._require("W", "Warden")
        if self.s["quest"] == "unasked":
            self.s["quest"] = "asked"
            return "The Warden asks for one iron ingot."
        if self.s["quest"] == "asked":
            return "The Warden is still waiting for an ingot."
        return "The Warden has nothing more to ask of you."

    def _do_deliver(self):
        self._require("W", "Warden")
        s, pack = self.s, self.s["hero"]["pack"]
        if s["quest"] not in ("unasked", "asked"):
            raise Refused("The Warden needs nothing else.")
        if not pack["ingot"]:
            raise Refused("You have no ingot.")
        pack["ingot"] -= 1
        s["quest"] = "done"
        pack["sigil"] += 1
        return "The Warden accepts the ingot and hands you the sigil."

    def _do_smelt(self):
        self._require("F", "forge")
        forge, pack = self.s["forge"], self.s["hero"]["pack"]
        if forge["job"] is not None:
            raise Refused("The forge is busy.")
        if pack["ore"] < SMELT_ORE:
            raise Refused(f"Smelting takes {SMELT_ORE} ore.")
        pack["ore"] -= SMELT_ORE
        forge["job"] = self.s["tick"] + SMELT_TICKS
        return f"The ingot will be ready at tick {forge['job']}."

    def _do_cancel(self):
        self._require("F", "forge")
        if self.s["forge"]["job"] is None:
            raise Refused("There is no job to cancel.")
        self.s["forge"]["job"] = None
        self.s["hero"]["pack"]["ore"] += SMELT_ORE
        return "You cancel the job and take back the ore."

    def _do_collect(self):
        self._require("F", "forge")
        forge = self.s["forge"]
        if not forge["tray"]:
            raise Refused("The tray is empty.")
        count, forge["tray"] = forge["tray"], 0
        self.s["hero"]["pack"]["ingot"] += count
        return f"You collect {count} ingot."

    def _do_buy(self, item):
        self._require("M", "merchant")
        hero = self.s["hero"]
        if item not in BUY:
            raise Refused("The merchant does not sell that.")
        if hero["gold"] < BUY[item]:
            raise Refused("You cannot afford that.")
        hero["gold"] -= BUY[item]
        hero["pack"][item] += 1
        return f"You buy a {item}."

    def _do_sell(self, item):
        self._require("M", "merchant")
        hero = self.s["hero"]
        if item not in SELL:
            raise Refused("The merchant will not buy that.")
        if not hero["pack"][item]:
            raise Refused("You have none to sell.")
        price = SELL[item]
        if item == "gem":
            bonus = 2 if hero["pack"]["charm"] else 1
            price *= bonus
        hero["pack"][item] -= 1
        hero["gold"] += price
        return f"You sell a {item} for {price} gold."

    def _do_save(self, slot):
        if slot not in SLOTS:
            raise Refused("Save to slot 1, 2 or 3.")
        snapshot = {key: copy.deepcopy(value) for key, value in self.s.items()}
        self.slots[slot] = snapshot
        return f"Saved to slot {slot}."

    def _do_load(self, slot):
        if slot not in self.slots:
            raise Refused("That slot is empty.")
        self.s = copy.deepcopy(self.slots[slot])
        return f"Loaded slot {slot}."

    def _do_schedule(self):
        return f"{len(self.s['scheduled'])} command(s) scheduled."

    def _do_help(self):
        return ("look, move n|s|e|w, open, mine, eat, talk, deliver, smelt, cancel, collect, "
                "buy ITEM, sell ITEM, survey, save 1-3, load 1-3, wait [N], at TICK COMMAND, "
                "schedule, help, quit")

    # Time

    def _at(self, words):
        if self.s["won"]:
            raise Refused("You have already left Emberhold.")
        if len(words) < 2 or words[1] not in SCHEDULABLE:
            raise Refused("Use: at TICK COMMAND, with an ordinary action.")
        tick = number(words[0], self.s["tick"] + 1, self.s["tick"] + MAX_WAIT)
        if len(words) - 2 != USAGE[words[1]]:
            raise Refused(f"Wrong number of words for {words[1]}.")
        if len(self.s["scheduled"]) >= MAX_SCHEDULED:
            raise Refused("Too many commands are scheduled.")
        self.s["scheduled"].append((tick, " ".join(words[1:])))
        return f"Scheduled for tick {tick}."

    def _wait(self, ticks, events):
        for _ in range(ticks):
            self.s["tick"] += 1
            self._deliver(self._job_is_due())
            self._run_scheduled(events)
        return f"It is now tick {self.s['tick']}."

    def _job_is_due(self):
        job = self.s["forge"]["job"]
        return job is not None and job <= self.s["tick"]

    def _deliver(self, due):
        if due:
            self.s["forge"]["tray"] += 1
            self.s["forge"]["job"] = None

    def _run_scheduled(self, events):
        tick = self.s["tick"]
        due = [command for when, command in self.s["scheduled"] if when == tick]
        self.s["scheduled"] = [entry for entry in self.s["scheduled"] if entry[0] != tick]
        for command in due:
            try:
                ok, message = True, self._apply(command.split(), events, {})
            except Refused as refusal:
                ok, message = False, str(refusal)
            events.append({"tick": tick, "command": command, "ok": ok, "message": message})

    # Reports

    def _survey(self, extra):
        started = time.perf_counter()
        units = 0
        origin = self.s["hero"]["position"]
        reached, frontier = {origin}, [origin]
        has_sigil = self.s["hero"]["pack"]["sigil"]
        while frontier:
            x, y = frontier.pop()
            units += 1
            for dx, dy in DIRECTIONS.values():
                near = (x + dx, y + dy)
                if near in reached or self._solid(*near) or near in self.s["crates"]:
                    continue
                if has_sigil or LAYOUT[near[1]][near[0]] != "G":
                    reached.add(near)
                    frontier.append(near)
        seen = set()
        for tile in set(self.s["trail"]):
            units += 1
            seen.add(tile)
        extra.update(reachable=len(reached), visited=len(seen), work_units=units,
                     elapsed_us=int((time.perf_counter() - started) * 1_000_000))
        return "Survey complete."

    def _map(self):
        rows = [list(row) for row in LAYOUT]
        if self.s["door_open"]:
            rows[3][7] = "."
        for x, y in self.s["crates"]:
            rows[y][x] = "C"
        x, y = self.s["hero"]["position"]
        rows[y][x] = "@"
        return ["".join(row) for row in rows]

    def _view(self):
        s, hero = self.s, self.s["hero"]
        return {
            "tick": s["tick"], "position": list(hero["position"]), "stamina": hero["stamina"],
            "gold": hero["gold"], "pack": dict(hero["pack"]),
            "crates": [list(crate) for crate in s["crates"]], "opened": list(s["opened"]),
            "door_open": s["door_open"], "quest": s["quest"],
            "forge": {"job_due": s["forge"]["job"], "tray": s["forge"]["tray"]}, "vein": s["vein"],
            "scheduled": [list(entry) for entry in s["scheduled"]], "won": s["won"],
        }


def main():
    game = Game()
    print(json.dumps({**game.execute("look"), "message": f"{VERSION}. Type help for commands."}),
          flush=True)
    for line in sys.stdin:
        if line.strip().lower() == "quit":
            break
        print(json.dumps(game.execute(line)), flush=True)


if __name__ == "__main__":
    main()
