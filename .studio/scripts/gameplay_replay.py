"""Replay player actions against a tracked Python game inside a bubblewrap sandbox.

Only the standard library is imported, so the rest of the studio works on hosts without a sandbox.
A host that cannot provide one is reported; the game is never run unconfined.
"""

import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import selectors
import shutil
import signal
import subprocess
import sys
import tempfile
import time

import configuration


ROOT = Path(__file__).resolve().parents[2]
BUDGET_KEYS = ("max_cases", "max_actions", "wall_seconds", "memory_mib", "output_kib")
MAX_ACTION_LENGTH = 200
MAX_TRACE_BYTES = 1 << 20
MAX_PROJECT_FILES = 2000
MAX_PROJECT_BYTES = 64 << 20
MAX_PROCESSES = 32
MAX_OPEN_FILES = 64
SCRATCH_BYTES = 16 << 20


class ReplayError(ValueError):
    """The request was refused."""


class UnsupportedHost(ReplayError):
    """This host cannot confine the game."""


# Inputs

def _budget(budget):
    if not isinstance(budget, dict) or set(budget) != set(BUDGET_KEYS) \
            or not all(type(value) is int and value > 0 for value in budget.values()):
        raise ReplayError(f"settings.playtest_budget needs exactly {', '.join(BUDGET_KEYS)} "
                          "as positive integers.")
    return dict(budget)


def _trace(path, budget):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > MAX_TRACE_BYTES:
        raise ReplayError(f"The trace must be a file of at most {MAX_TRACE_BYTES} bytes.")
    raw = path.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise ReplayError("The trace is not valid UTF-8 JSON.") from None
    if not isinstance(data, dict) or set(data) != {"cases"}:
        raise ReplayError('The trace must be {"cases": [["action", ...], ...]}.')
    cases = data["cases"]
    if not isinstance(cases, list) or not 0 < len(cases) <= budget["max_cases"]:
        raise ReplayError(f"The trace needs 1 to {budget['max_cases']} cases.")
    for number, actions in enumerate(cases, 1):
        if not isinstance(actions, list) or not 0 < len(actions) <= budget["max_actions"]:
            raise ReplayError(f"Case {number} needs 1 to {budget['max_actions']} actions.")
        for action in actions:
            if not (isinstance(action, str) and 0 < len(action) <= MAX_ACTION_LENGTH
                    and action.isascii() and action.isprintable()):
                raise ReplayError(f"Case {number}: actions are 1 to {MAX_ACTION_LENGTH} printable "
                                  "ASCII characters.")
            if "://" in action:
                raise ReplayError(f"Case {number}: actions cannot carry network addresses.")
    return cases, hashlib.sha256(raw).hexdigest()


def _git(root, *args):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    command = ["git", "-C", str(root), "-c", "core.fsmonitor=false", "--literal-pathspecs", *args]
    return subprocess.run(command, env=env, capture_output=True, timeout=30)


def _snapshot(root, game):
    """Read the tracked regular files under the game's directory: all the sandbox will see."""
    root = Path(root).resolve()
    relative = PurePosixPath(game)
    if not game or relative.is_absolute() or ".." in relative.parts or relative.as_posix() != game \
            or relative.suffix != ".py":
        raise ReplayError("The game must be a project-relative path to a .py file.")
    folder = relative.parent
    listing = _git(root, "ls-files", "-z", "--stage", "--", folder.as_posix())
    if listing.returncode:
        raise ReplayError("The project must be a Git working tree.")
    tracked = {}
    for entry in listing.stdout.split(b"\0"):
        if entry:
            details, name = entry.split(b"\t", 1)
            tracked[os.fsdecode(name)] = details.split()[0]
    if tracked.get(game) not in (b"100644", b"100755"):
        raise ReplayError(f"{game} is not a regular file tracked by Git.")
    files, total = {}, 0
    for name, mode in sorted(tracked.items()):
        if mode not in (b"100644", b"100755"):
            continue
        path = root / name
        if path.resolve() != path:
            raise ReplayError(f"{name} is reached through a symbolic link.")
        if not path.is_file():
            if name == game:
                raise ReplayError(f"{game} is missing from the working tree.")
            continue
        total += path.stat().st_size
        if len(files) >= MAX_PROJECT_FILES or total > MAX_PROJECT_BYTES:
            raise ReplayError(f"The game's directory exceeds {MAX_PROJECT_FILES} tracked files or "
                              f"{MAX_PROJECT_BYTES} bytes. Move the game into its own directory.")
        files[PurePosixPath(name).relative_to(folder).as_posix()] = path.read_bytes()
    return files, relative.name


# Sandbox

def _tool(name):
    return shutil.which(name, path="/usr/bin:/bin")


def _interpreter():
    python = os.path.realpath(getattr(sys, "_base_executable", None) or sys.executable)
    prefix = os.path.realpath(sys.base_prefix)
    mounts = []
    if prefix != "/usr" and not prefix.startswith("/usr/"):
        home = os.path.realpath(os.path.expanduser("~"))
        if prefix == "/" or home == prefix or home.startswith(prefix + "/"):
            raise UnsupportedHost(f"The Python installation at {prefix} is too broad to expose.")
        mounts = ["--ro-bind", prefix, prefix]
    return python, mounts


def _sandbox(snapshot=None):
    """The bubblewrap command up to and including `--`."""
    if sys.platform != "linux":
        raise UnsupportedHost("gameplay-replay needs Linux with bubblewrap and prlimit.")
    if os.geteuid() == 0:
        raise UnsupportedHost("Run as an ordinary user: the process limit does not bind root.")
    bwrap = _tool("bwrap")
    if not bwrap or not _tool("prlimit"):
        raise UnsupportedHost("Install bubblewrap (bwrap) and util-linux (prlimit) in /usr/bin.")
    command = [bwrap, "--unshare-all", "--unshare-user", "--disable-userns", "--die-with-parent",
               "--new-session", "--cap-drop", "ALL", "--ro-bind", "/usr", "/usr"]
    for path in ("/bin", "/lib", "/lib32", "/lib64", "/sbin"):
        if os.path.islink(path):
            command += ["--symlink", os.readlink(path), path]
        elif os.path.isdir(path):
            command += ["--ro-bind", path, path]
    command += ["--ro-bind-try", "/etc/ld.so.cache", "/etc/ld.so.cache", *_interpreter()[1],
                "--proc", "/proc", "--dev", "/dev", "--remount-ro", "/dev",
                "--size", str(SCRATCH_BYTES), "--tmpfs", "/tmp"]
    if snapshot:
        command += ["--ro-bind", str(snapshot), "/game", "--chdir", "/game"]
    command += ["--remount-ro", "/", "--clearenv", "--setenv", "PATH", "/usr/bin",
                "--setenv", "HOME", "/tmp", "--setenv", "LANG", "C.UTF-8", "--"]
    return command


def unsupported_reason():
    """Why this host cannot confine a game, or None when it can."""
    try:
        command = _sandbox() + [_tool("prlimit"), "--core=0", "--", _interpreter()[0], "-s", "-B",
                                "-c", "pass"]
        probe = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
    except UnsupportedHost as error:
        return str(error)
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"The sandbox probe could not run: {error}"
    if probe.returncode:
        detail = probe.stderr.decode("utf-8", "replace").strip()[:300]
        return f"The sandbox probe failed (bubblewrap 0.8+ and user namespaces are required): {detail}"
    return None


def _run_case(command, actions, deadline, output_limit):
    """Run one process. Return (outcome, exit code, stdout, stderr); outcome names a broken budget."""
    pending = memoryview("".join(action + "\n" for action in actions).encode("ascii"))
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=True)
    captured = {process.stdout: bytearray(), process.stderr: bytearray()}
    outcome, size = None, 0
    try:
        with selectors.DefaultSelector() as selector:
            os.set_blocking(process.stdin.fileno(), False)
            selector.register(process.stdin, selectors.EVENT_WRITE)
            for stream in captured:
                selector.register(stream, selectors.EVENT_READ)
            while selector.get_map() and not outcome:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    outcome = "timeout"
                    break
                for key, _ in selector.select(remaining):
                    stream = key.fileobj
                    if stream is process.stdin:
                        try:
                            pending = pending[os.write(key.fd, pending[:4096]):]
                        except BrokenPipeError:
                            pending = pending[:0]
                        if not pending:
                            selector.unregister(stream)
                            stream.close()
                        continue
                    chunk = os.read(key.fd, 4096)
                    if not chunk:
                        selector.unregister(stream)
                        continue
                    captured[stream] += chunk[:output_limit - size]
                    if len(chunk) > output_limit - size:
                        outcome, size = "output_limit", output_limit
                        break
                    size += len(chunk)
        if not outcome:
            try:
                process.wait(max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                outcome = "timeout"
    finally:
        # Killing bubblewrap tears down its PID namespace, including detached descendants.
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        _await_close(captured)
        for stream in (process.stdin, *captured):
            try:
                stream.close()
            except BrokenPipeError:
                pass
    return outcome, process.returncode, bytes(captured[process.stdout]), bytes(captured[process.stderr])


def _await_close(streams, seconds=5):
    """Wait until every descendant holding an output pipe has gone."""
    deadline = time.monotonic() + seconds
    with selectors.DefaultSelector() as selector:
        for stream in streams:
            selector.register(stream, selectors.EVENT_READ)
        while selector.get_map() and time.monotonic() < deadline:
            for key, _ in selector.select(max(0, deadline - time.monotonic())):
                if not os.read(key.fd, 65536):
                    selector.unregister(key.fileobj)


# Replay

def replay(root, game, trace, budget):
    """Validate everything, then run each case in a fresh sandbox and return the evidence."""
    budget = _budget(budget)
    cases, trace_hash = _trace(trace, budget)
    files, name = _snapshot(root, game)
    reason = unsupported_reason()
    if reason:
        raise UnsupportedHost(reason)
    head = _git(root, "rev-parse", "--verify", "HEAD")
    started = time.monotonic()
    deadline = started + budget["wall_seconds"]
    output_left = budget["output_kib"] * 1024
    results, exhausted = [], False
    with tempfile.TemporaryDirectory(prefix="studio-replay-") as snapshot:
        for relative, content in files.items():
            target = Path(snapshot) / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        command = _sandbox(snapshot) + [
            _tool("prlimit"), f"--as={budget['memory_mib'] << 20}",
            f"--cpu={math.ceil(budget['wall_seconds'])}", f"--fsize={SCRATCH_BYTES}",
            f"--nofile={MAX_OPEN_FILES}", f"--nproc={MAX_PROCESSES}", "--core=0", "--",
            _interpreter()[0], "-s", "-B", "-u", f"/game/{name}"]
        for index, actions in enumerate(cases, 1):
            result = {"index": index, "actions": actions, "status": "not_run", "exit_code": None,
                      "seconds": 0.0, "stdout": "", "stderr": ""}
            results.append(result)
            exhausted = exhausted or time.monotonic() >= deadline
            if exhausted:
                continue
            case_started = time.monotonic()
            outcome, code, stdout, stderr = _run_case(command, actions, deadline, output_left)
            output_left -= len(stdout) + len(stderr)
            exhausted = outcome is not None
            # bubblewrap reports a signal as 128 plus its number.
            status = outcome or ("completed" if code == 0 else "killed" if code > 128 or code < 0
                                 else "error")
            result.update(status=status, exit_code=None if outcome else code,
                          seconds=round(time.monotonic() - case_started, 3),
                          stdout=stdout.decode("utf-8", "replace"),
                          stderr=stderr.decode("utf-8", "replace"))
    if exhausted:
        status = "budget_exhausted"
    else:
        status = "completed" if all(r["status"] == "completed" for r in results) else "failed"
    digest = hashlib.sha256()
    for relative, content in sorted(files.items()):
        digest.update(f"{relative}\0{len(content)}\0".encode("utf-8", "surrogateescape") + content)
    return {
        "schema": 1,
        # "completed" means each process exited with 0. It says nothing about the game being correct.
        "status": status,
        "game": {"path": game, "sha256": hashlib.sha256(files[name]).hexdigest(),
                 "snapshot_sha256": digest.hexdigest(), "snapshot_files": len(files),
                 "git_head": head.stdout.decode().strip() if head.returncode == 0 else None},
        "trace_sha256": trace_hash,
        "budget": budget,
        "wall_seconds_used": round(time.monotonic() - started, 3),
        "output_bytes": budget["output_kib"] * 1024 - output_left,
        "cases": results,
    }


# Command line

def handle(args):
    try:
        settings_root = ROOT
        if args.budget_from:
            settings_root = args.budget_from.resolve()
            def repository(checkout):
                result = _git(checkout, "rev-parse", "--git-common-dir")
                if result.returncode:
                    raise ReplayError("The budget checkout must be a worktree of this project.")
                return (checkout / os.fsdecode(result.stdout).strip()).resolve()
            if repository(ROOT) != repository(settings_root):
                raise ReplayError("The budget checkout belongs to a different project.")
        settings = configuration.load_config(settings_root)[1]
        result = replay(ROOT, args.game, args.trace, settings.get("playtest_budget"))
    except UnsupportedHost as error:
        print(f"gameplay-replay: unsupported host: {error}", file=sys.stderr)
        return 3
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"gameplay-replay: {error}", file=sys.stderr)
        return 2
    # ASCII output keeps control characters from the game out of the terminal.
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "completed" else 1


def register(subparsers) -> None:
    parser = subparsers.add_parser("gameplay-replay",
                                   help="Replay player actions against a Python game in a sandbox")
    parser.add_argument("game", help="Git-tracked .py file, relative to the project root")
    parser.add_argument("trace", help='JSON file: {"cases": [["action", ...], ...]}')
    parser.add_argument("--budget-from", type=Path, metavar="DIRECTOR_CHECKOUT",
                        help="Read the effective budget from the director's worktree of this project")
    parser.set_defaults(handler=handle)
