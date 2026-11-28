# Emberhold player manual

Emberhold is a small turn-based puzzle adventure. Earn the Warden's sigil and walk out through the east gate.

## Playing

Run `python3 game.py` (Python 3.10 or later, no packages). Type one command per line; each line produces one line of JSON. The same input always produces the same output, except for the measured `elapsed_us`. To replay a session, pipe a file of commands: `python3 game.py < session.txt`. `quit` or end of input exits. Nothing is written to disk, and saves last only while the program runs.

Commands are plain text (`move e`) or JSON (`{"cmd": "move", "args": ["e"]}`).

## Map

```
###########
#M.F.W.#.H#
#......#..#
#.@C.C.D..G
#......#..#
#V.H..H#..#
###########
```

`@` you, `#` wall, `.` floor, `C` crate, `D` locked door, `G` gate, `M` merchant, `F` forge, `W` Warden, `V` ore vein, `H` chest. Positions are `[x, y]`, counted from the top-left corner `[0, 0]`; you start at `[2, 3]`. North is up.

You cannot walk through walls, the merchant, the forge, the Warden, the vein or chests. To use one of these, stand directly north, south, east or west of it.

## Commands

| Command | Effect |
|---|---|
| `look` | Show the map |
| `move n\|s\|e\|w` | Step, or push a crate |
| `open` | Open an adjacent chest |
| `mine` | Take one ore from the vein |
| `eat` | Eat a ration |
| `talk`, `deliver` | Speak to the Warden, or hand over an ingot |
| `smelt`, `cancel`, `collect` | Use the forge |
| `buy ITEM`, `sell ITEM` | Trade with the merchant |
| `survey` | Count the tiles you can reach and have visited |
| `save N`, `load N` | Slots 1 to 3 |
| `wait`, `wait N` | Let 1 to 100 ticks pass |
| `at TICK COMMAND` | Perform an action at a future tick |
| `schedule` | Count the pending scheduled actions |

A refused command changes nothing.

## Rules

**Stamina** starts at 20 and always stays between 0 and 20. Walking is free. Pushing a crate costs 3 and mining costs 4. An action you cannot afford is refused. A ration restores 8, up to the maximum. You start with 2 rations and 10 gold.

**Crates** move one tile away from you. A crate can never enter a wall, a closed door, the gate, a person, a fixture or another crate.

**Chests** each pay out once. One holds the iron key. Walking into the locked door with the key opens it; you keep the key.

**Ore and forge.** The vein holds 4 ore. `smelt` uses 2 ore and takes 5 ticks; the forge runs one job at a time. A finished ingot waits in the tray until you `collect` it. `cancel` stops an unfinished job and returns its 2 ore. A job either returns its ore or yields its ingot, never both.

**The Warden** needs one ingot and accepts it at any time, even before you have asked what is needed. In return you receive the sigil, which opens the gate.

**Merchant.** You can buy a ration (3 gold) or a charm (4 gold). The merchant pays 2 for ore, 6 for a gem, 8 for an ingot and 2 for a charm. Carrying a charm doubles the price of gems. Extra charms add nothing.

**Time** passes only with `wait`. At each new tick the forge first finishes any job that is due, then the actions scheduled for that tick run in the order you scheduled them. A job started at tick 0 is therefore finished at tick 5, before any action scheduled for tick 5. A scheduled action follows the usual rules from wherever you stand then, and its result appears in `events`. You can schedule up to 10 actions, up to 100 ticks ahead: movement, `open`, `mine`, `eat`, the Warden, forge and merchant actions.

**Saving** records the whole game: you, your pack, the world, the clock and scheduled actions. Loading returns everything to exactly that moment.

**Survey** reports `reachable` (tiles you can walk to now without pushing anything), `visited` (distinct tiles you have stood on), `work_units` (each reachable tile and each distinct visited tile is examined once) and `elapsed_us`. The work depends on the map and where you have been, never on how many steps or commands it took, and `work_units` is never above 100.

## Responses

Every response has `ok`, `message`, `tick`, `position`, `stamina`, `gold`, `pack` (a count for each of `ore`, `ingot`, `ration`, `gem`, `charm`, `key`, `sigil`), `crates`, `opened`, `door_open`, `quest`, `forge` (`job_due`, `tray`), `vein`, `scheduled`, `won` and `events`. `look` adds `map`, and `survey` adds its four figures.

## Reporting what you observe

Report behaviour that contradicts this manual, from what you see while playing. Fill in a copy of `report_template.json`, one entry per problem:

- `commands`: the full sequence from a fresh start that shows the problem (at most 2000).
- `expected` and `observed`: what this manual says, and what happened.
- `severity`: `critical` (progress blocked, state corrupted or lost), `high` (a significant feature fails), `medium` (the experience is degraded) or `low` (minor).
- `check`: one machine-readable statement of the **correct** behaviour. `step` is the position (from 1) of the command whose response you are testing, `path` is a field such as `stamina`, `pack.ore`, `forge.tray`, `events.0.ok` or `crates.0.1`, and `op` is one of `==`, `!=`, `<`, `<=`, `>`, `>=`. Compare with a `value`, or with an earlier response through `"value_from": {"step": 2, "path": "pack.ore"}`. `elapsed_us` cannot be checked because it varies between runs.

Record `time_spent_seconds`. Set `tokens` to `{"input": N, "output": N}` only if you have real measurements; otherwise leave it `null`. An empty `findings` list is a valid result.

Example entry, describing correct behaviour that you would **not** need to report:

```json
{"id": "1", "title": "Walking costs stamina", "severity": "low",
 "expected": "Walking is free", "observed": "Stamina fell",
 "commands": ["move s"], "check": {"step": 1, "path": "stamina", "op": "==", "value": 20}}
```
