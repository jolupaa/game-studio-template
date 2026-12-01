---
name: adversarial-playtesting
description: >
  Plans and runs adversarial playtest sessions on your own game: pick a player persona that
  tries to break the rules (speedrunner, sequence breaker, hoarder, button masher, rage
  quitter), write a charter, play or script normal control sequences, and turn what breaks
  into replayable, ranked findings. Routes to the specialist adversarial skills. Use when
  the user asks to break, stress or "try to cheese" a build, run a bug bash, plan a QA
  pass before a milestone, or triage a pile of playtest bug notes. Not for fun or
  readability playtests with real players (use the designer's playtest process), and not
  for attacking servers, networks or software you do not own.
---

# Adversarial Playtesting

An adversarial session plays the game the way the rules allow but the designer did not
intend, on purpose, with notes good enough that someone else can replay every break. It
only uses the inputs a player has: controller, keyboard, touch and the game's own menus.

## Standalone use

Run `python3 scripts/triage_findings.py --demo` from this skill’s directory for the standalone fixture.
The persona table names optional Game Studio Suite specialists. For a standalone session, script the replay in the project’s own test runner.
Named engine and design skills are optional, separate installs. The fixture runs with Python alone.

## When it applies

- A playable build or a headless rules layer exists and the team wants it broken before
  players do.
- A milestone, demo or release candidate needs a structured bug bash.
- Playtest notes arrive as prose ("I got stuck somewhere in the caves") and need to become
  findings with build, inputs and reproduction rate.

## Procedure

Before the first exploratory input, select the bounded runner, assign a total case allowance and start a trace ledger. Record each invocation, case count and evidence file. Use the same limits for exploration and confirmation. If the build cannot run within them, record the uncovered risk and return it to the director.

1. **Fix the target.** Record the build ID or commit, platform, input device and any
   debug settings. Findings against an unknown build are not actionable.
2. **Pick one persona per session** and write a one-paragraph charter: goal, area, time
   box (30 to 60 minutes) and the rules the persona tries to bend. Use
   [references/session-template.md](references/session-template.md).

   | Persona | Tries to | Hand off to |
   | --- | --- | --- |
   | Speedrunner | skip content, cancel animations, clip through geometry | `gameplay-exploit-discovery`, `physics-and-collision-testing` |
   | Sequence breaker | reach areas or bosses out of order, spend keys wrongly | `progression-breaking` |
   | Hoarder | farm, buy low and sell high, duplicate items | `game-economy-exploitation-testing` |
   | Button masher | press everything at once, pause and unpause, alt-tab | `fuzz-testing`, `gameplay-stress-testing` |
   | Rage quitter | quit, crash or lose power during saves and transitions | `save-state-integrity`, `fault-injection` |
   | Co-op partner | do things in a session the other player owns | `multiplayer-security-testing` |

3. **Play, then script.** Start with a player-chosen sequence through the assigned runner. When a break reproduces, capture the
   exact input sequence or seed and move it into the specialist skill's scripted check, so
   it becomes a regression test rather than a story.
4. **Write each finding** with: id, build, skill, category, severity, repro (inputs or seed),
   expected, observed, rate (`k/n` attempts) and an optional `signature` for deduplication.
5. **Triage.** Run `python3 scripts/triage_findings.py findings.json`. It rejects findings
   that cannot be replayed, merges duplicates by category and signature, and ranks by
   severity then reproduction rate. `--demo` runs its self-check.
6. **Hand over.** File blockers and majors to the owning role with the replay. Keep the
   session note with the charter, the time spent and what was *not* covered.

## Engine tools

- **Godot:** run scripted sessions headless with the `godot-gdscript-headless-testing`
  runner; drive inputs with `Input.parse_input_event()` or `Input.action_press()` inside the
  test; read state through the game's own nodes.
- **Unity:** Unity Test Framework PlayMode tests with the Input System's `InputTestFixture`
  (`Press`, `Release`, `Set`), run with `-batchmode -runTests -testPlatform PlayMode`. See
  `unity-input-system` and `unity-mcp-orchestrator` for editor-driven runs.
- **Unreal:** Automation Spec or Functional Tests, run with
  `-ExecCmds="Automation RunTests <Filter>;Quit" -unattended -nullrhi`; `unreal-mcp` or the
  `unreal-5-9` skill (if installed) for simulated input and probes in PIE.
- **Any engine:** a deterministic rules layer callable from a plain test is the cheapest
  target; most specialist skills ship a Python reference fixture that shows the shape.

## Verification

- Every accepted finding replays from its recorded inputs on the recorded build.
- The triage script exits 0 on the final findings file.
- Each blocker or major has a scripted regression check in the matching specialist skill.

## Failure patterns

| Pattern | Fix |
| --- | --- |
| "Sometimes the door doesn't open" with no build or inputs | Reject in triage; replay until `k/n` is known |
| Same exploit filed five times by five testers | Agree a `signature` per mechanic; triage merges them |
| Sessions wander and cover nothing in depth | One persona, one area, one time box per charter |
| Breaks fixed but never re-checked | Script the replay before closing; rerun on the fix build |

## Limits

Adversarial play finds rule breaks, not whether the game is fun; that needs real players.
Hand-play coverage is uneven; the specialist skills' exhaustive or seeded searches give the
coverage claims. Stay inside the game's normal inputs and your own builds: no memory
editing, packet tools, or third-party cheat software.

## Done when

The charter's time box is spent, every finding passes triage, blockers and majors are
handed over with replays, and the session note states what was not covered.
