# Emberhold playtest results

On November 30, 2026, three fresh native Orca workers played the same offline puzzle adventure on Linux. Each used Claude Code Sonnet 5.5 at medium effort and received the player manual, an executable interface and a report format. The answer key, repaired game, prior findings and other reviewers' work were excluded from the game checkout. Each session had its own worktree. Both roles used a local Claude override after the original Codex attempts reached a subscription limit.

## Controlled comparison

| Metric | QA alone | QA and adversarial combined |
|---|---:|---:|
| Cases executed / allowed | 40 / 40 | 20 + 20 / 40 |
| Submitted observations | 8 | 14 |
| Distinct seeded defects confirmed | 7 / 7 | 7 / 7 |
| Severity-weighted coverage | 35 / 35 | 35 / 35 |
| False positives | 0 / 8 | 0 / 14 |
| Regressions failing on the faulty build and passing on the reference | 8 / 8 | 14 / 14 |
| Severity labels matching the seeded impact | 4 / 7 | 4 / 7 |
| Median inputs per credited reproduction | 10 | 10 |
| Summed reviewer time | 182 s | 358 s |
| Input tokens including cache reads and writes | 1,526,916 | 2,723,802 |
| Output tokens | 23,874 | 46,830 |

With 20 cases each, the QA reviewer detected six seeded defects and the adversarial reviewer detected seven. The adversarial reviewer found the stackable charm pricing error its paired reviewer missed. With the full 40-case allowance, QA found the pricing error too. This small, deterministic game provides one comparison. The additional reviewer improved coverage over the half-budget QA session and added no unique defect over the full-budget baseline. [Scoring output](controlled/comparison.json)

The two arms each had a 2,400-second allowance. The combined arm split it equally. Time is summed from each native dispatch start to its completion receipt, rounded up to whole seconds. Token counts are summed per distinct Claude response ID from the local sessions. Input includes ordinary input, cache creation and cache reads. Earlier interrupted Codex attempts are excluded. [Usage breakdown](controlled/usage.json)

Each runner receipt was matched to the SHA-256 of its trace and checked for case count. The baseline ran 783 actions and the combined arm ran 1,304. The largest case had 123 actions, below the limit of 200. The adversarial reviewer disclosed seeing task and dispatch metadata while locating its budget. It saw no prior results. One baseline finding ran once in that session and subsequently reproduced in the independent scorer. The scorer judges survey performance by deterministic work units. [Trace audit](controlled/trace-audit.json)

## Reproduce the scoring

From the template root, run the seven isolated defect controls and the seven healthy controls, then score the observations delivered by the reviewers.

```sh
bench=.studio/tests/gameplay_benchmark/bench.py
reports=docs/evaluations/emberhold/controlled
python3 "$bench" controls
python3 "$bench" compare --budget-seconds 2400 \
  --baseline "$reports/baseline.json" \
  --combined "$reports/qa.json" "$reports/adversarial.json"
```

The reports retain the reviewers' commands and expected-state predicates. The director supplied timing, token counts and protocol notes. To run new blind sessions, export the game into a new workspace without this directory or the benchmark implementation in its history. [Benchmark procedure](../../GAMEPLAY_BENCHMARK.md)

## Pilot and resulting changes

The first baseline reviewer disclosed an exploratory probe of about 50,000 actions. The adversarial reviewer also ran an exploratory session outside the assigned runner. The submitted reproductions replayed, but the pilot is ineligible for the controlled comparison. We kept the reports, added a protocol-deviation field to the scorer, and revised both role guides and the adversarial skill to require bounded exploration from the first input. The controlled repeat used a total case allowance and retained the trace receipts from exploration as well as confirmation. [Pilot results and exclusion reasons](pilot/comparison.json)
