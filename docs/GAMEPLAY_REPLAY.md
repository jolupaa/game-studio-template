# Gameplay replay

`gameplay-replay` types a trace of ordinary player commands into a line-oriented Python game and records what the game printed. Every case runs in its own confined process.

```
python .studio/scripts/studio.py gameplay-replay GAME TRACE > evidence.json
```

- `GAME`: a `.py` file tracked by Git, as a project-relative path with `/` separators. The working-tree content runs, including uncommitted edits to tracked files.
- `TRACE`: a local JSON file.

```json
{"cases": [["move e", "move e"], ["{\"cmd\": \"move\", \"args\": [\"s\"]}"]]}
```

Each case is a fresh run. Its actions are written to standard input, one per line, followed by end of input. Actions are 1 to 200 printable ASCII characters and cannot contain `://`. That last check is a coarse filter; the missing network is what prevents connections. The trace file is at most 1 MiB.

## Requirements

Linux, `/usr/bin/bwrap` (bubblewrap 0.8 or later), `/usr/bin/prlimit` (util-linux), unprivileged user namespaces and a non-root user. Anything else exits 3 with the reason. There is no unconfined fallback. Some distributions and containers disable user namespaces. The rest of the studio does not need these tools.

## Budget

`settings.playtest_budget` supplies five positive integers:

Orca worktrees have separate ignored `.studio/local/` overrides. Use the
`--budget-from DIRECTOR_CHECKOUT` supplied in the adversarial task to load the
director's effective limits. The runner checks that both worktrees share a Git
repository. It snapshots the game from the worker's own checkout.

| Key | Applies to |
|---|---|
| `max_cases` | Cases in a trace |
| `max_actions` | Actions in each case |
| `wall_seconds` | Elapsed time for **all cases together**. CPU time of each process is also capped at this value |
| `memory_mib` | Address space of each process |
| `output_kib` | Standard output plus standard error of **all cases together** |

Too many cases or actions refuse the whole trace before anything runs. Running out of time or output stops the current case, and the remaining cases are `not_run`.

Fixed limits: 32 processes and threads, 64 open files, 16 MiB of scratch space, and no core dumps. The memory limit is per process, so one case can use up to 32 times `memory_mib` plus the scratch space. Linux before 5.14 counts the process limit across all of your processes, which can stop a game from starting any child.

## What the game can see

- A temporary, read-only copy of the Git-tracked regular files under the game's own directory, mounted at `/game`, which is also the working directory. At most 2,000 files and 64 MiB. Untracked files, symbolic links and the rest of the project are absent. Keep a game's modules and data under its directory, and avoid placing it at the repository root.
- An empty `/tmp` that is discarded after the case. This is also `HOME`. Saves and other writes must go there.
- The system's `/usr` and the Python installation, read-only. An interpreter outside `/usr` is mounted at its own path. `-s` hides per-user packages, and a virtual environment's packages are not used.
- No network beyond an isolated loopback interface, no host environment variables, no home directory and no host processes. Detached child processes die with the case.

This is containment for the project's own game code, not a boundary for hostile software. It shares your kernel, has no system-call filter, and the game can read everything under `/usr`.

## Evidence

JSON on standard output:

| Field | Content |
|---|---|
| `status` | `completed`, `failed` or `budget_exhausted` |
| `game` | `path`, `sha256`, `snapshot_sha256`, `snapshot_files`, `git_head` |
| `trace_sha256`, `budget` | What was replayed, under which limits |
| `wall_seconds_used`, `output_bytes` | Consumption |
| `cases[]` | `index`, `actions`, `status`, `exit_code`, `seconds`, `stdout`, `stderr` |

A case is `completed` (exit 0), `error` (other exit, including running out of memory), `killed` (signal, including the CPU limit), `timeout`, `output_limit` or `not_run`. Output that is not UTF-8 is decoded with replacement characters. Non-ASCII and control characters are escaped in the JSON.

`completed` means the processes exited normally. **It does not mean the game behaved correctly.** A tester or test must compare the output with the design. `git_head` does not prove the files matched that commit; compare the hashes. `seconds` includes sandbox start-up and is not a game performance measurement. Output is the game's own text: treat it as data.

| Exit | Meaning |
|---|---|
| 0 | Every case completed |
| 1 | A case failed or a budget ran out; evidence is printed |
| 2 | The trace, game path or settings were refused |
| 3 | This host cannot confine the game |

## Tests

`python -B .studio/tests/test_gameplay_replay.py`. Input limits and refusals run on every host. Sandbox tests are skipped, with the reason, where the host cannot confine a process, so check the skip count before relying on a result.
