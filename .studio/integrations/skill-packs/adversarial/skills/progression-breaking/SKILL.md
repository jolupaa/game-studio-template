---
name: progression-breaking
description: >
  Searches your game's progression for softlocks, sequence breaks and unreachable
  requirements by modelling rooms, gates, keys, abilities and flags as a state graph and
  exploring every reachable state, then checking that the goal stays reachable from each
  one. Use when a player can get stuck, spend a key or resource where it strands them,
  reach a boss or area out of order, skip a tutorial gate, or when a level or quest graph
  changes. Not for level layout or pacing quality (level-design) or for save corruption
  (save-state-integrity).
---

# Progression Breaking

A softlock is a reachable state from which the goal is no longer reachable. A sequence
break is a route to a milestone that skips a gate the designer meant to be required. Both
are properties of the progression graph, so they can be searched instead of stumbled on.

## Standalone use

Run `python3 scripts/softlock_search.py --demo` from this skill’s directory for the standalone fixture.
Optional Game Studio Suite companions mentioned below include `physics-and-collision-testing`, `save-state-integrity`.
Named engine and design skills are optional, separate installs. The fixture runs with Python alone.

## Procedure

1. **Extract the graph** from level data or the quest table, not from memory: locations,
   passages and what each needs (nothing, an ability, a consumable key, a flag), pickups,
   one-way drops, and points of no return.
2. **Define the state** as only what changes reachability: location, consumables held,
   doors opened, abilities and flags. Everything else (health, cosmetics) stays out, or the
   search explodes.
3. **Explore forward** breadth-first from the start state with a state budget, recording a
   parent pointer per state so any state has a replay route.
4. **Check backward reachability**: mark goal states alive and propagate to predecessors.
   Every reachable state that is not alive is a softlock; report the shortest route to it.
5. **Check required gates:** any goal state missing a required flag is a sequence break.
   Ask the designer whether each break is a bug or intended speedrun tech.
6. **Fix** with keyed locks instead of generic keys, refunds, respawning consumables,
   one-way exits that lead back, or an explicit "return to hub" option; rerun.
   `scripts/softlock_search.py` is a runnable reference: a generic key spent on an optional
   door strands the player, and a dedicated boss key fixes it.
7. **Run the search in CI** whenever the level or quest data changes.

## Engine tools

- **Godot:** keep progression in `Resource` files (see `godot-resources`); load them in a
  headless test and build the graph from them so the test sees real data.
- **Unity:** `ScriptableObject` progression tables (see `unity-scriptableobjects`) read in an
  EditMode test.
- **Unreal:** Data Assets or Data Tables read in an Automation test; Gameplay Tags make
  gates and flags easy to enumerate.
- **Any engine:** export the graph to JSON at build time and run the search outside the
  engine; it is pure data.

## Verification

The search finds the known softlock in a deliberately broken map, finds none after the fix,
and reports state counts within budget. A replay route for each reported softlock works in
the build.

## Failure patterns

| Pattern | Fix |
| --- | --- |
| State count explodes | Remove state that does not affect reachability; abstract counts to 0/1/many |
| Search says reachable, players stuck | Graph is missing a physical constraint (jump height, one-way drop); add it |
| Breaks reported everywhere | Required-flag list is wrong or gates are not modelled |
| Softlock only after save and reload | Save drops a flag; check with `save-state-integrity` |

## Limits

The result is only as true as the extracted graph. Physical traversal (can this jump be
made?) needs movement tests or `physics-and-collision-testing`; this skill takes it as an
input edge.

## Done when

The graph is generated from game data, no reachable state is a softlock, every sequence
break is fixed or accepted in writing, and the search runs on data changes.
