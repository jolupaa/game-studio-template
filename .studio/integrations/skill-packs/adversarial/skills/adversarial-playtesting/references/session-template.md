# Adversarial session template

Copy this into the session note. Keep one persona and one area per session.

```markdown
## Charter
- Build: <commit or build ID>, platform, input device
- Persona: <speedrunner | sequence breaker | hoarder | button masher | rage quitter | co-op partner>
- Area: <level, system or menu>
- Time box: <minutes>
- Rules to bend: <the design rules this persona attacks, e.g. "one hit per cooldown">
- Out of scope: <what this session will not touch>

## Log
| Time | Inputs or seed | Expected | Observed |
| --- | --- | --- | --- |

## Coverage
- Covered: ...
- Not covered: ...
```

Findings file (JSON list), one object per finding:

```json
{
  "id": "F12",
  "build": "0.4.2+3f1c",
  "skill": "progression-breaking",
  "category": "softlock",
  "severity": "blocker",
  "repro": "cellar key -> treasure door -> boss door",
  "expected": "boss door can still be opened",
  "observed": "no key left; boss unreachable",
  "rate": "3/3",
  "signature": "generic-key-spent-on-optional-door"
}
```

`category` is one of: exploit, softlock, sequence-break, crash, physics, save,
performance, economy, authority, other. `severity` is one of: blocker, major, minor,
polish. `rate` is `k/n`, successful reproductions over attempts.
