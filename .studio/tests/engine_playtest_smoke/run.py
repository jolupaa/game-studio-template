#!/usr/bin/env python3
"""Run one small movement scenario in locally installed engines, offline and in disposable projects.

Linux with bubblewrap only. Engines are named explicitly; nothing is detected or downloaded.
This is a manual smoke check, deliberately outside unit-test discovery.
"""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time


HERE = Path(__file__).resolve().parent
EVIDENCE = re.compile(r"PLAYTEST (\{[^{}]*\})")
# Metres. The wall's near face is at x=3, the body is 1 wide and 120 ticks at 60 Hz of input is 6 m.
EXPECTED = {
    "wall": {"walk_x": (2.40, 2.51), "rest_y": (0.45, 0.56), "rise": (1.05, 1.40), "final_y": (0.45, 0.56)},
    "open": {"walk_x": (5.80, 6.10), "rest_y": (0.45, 0.56), "rise": (1.05, 1.40), "final_y": (0.45, 0.56)},
}


def judge(rows):
    """Both scenarios, twice each, inside the expected ranges and repeating exactly."""
    problems = []
    for scenario, ranges in EXPECTED.items():
        found = [row for row in rows if row.get("scenario") == scenario]
        if len(found) != 2:
            problems.append(f"{scenario}: expected 2 observations, got {len(found)}")
            continue
        for row in found:
            for key, (low, high) in ranges.items():
                value = row["peak_y"] - row["rest_y"] if key == "rise" else row[key]
                if not low <= value <= high:
                    problems.append(f"{scenario}: {key}={value:.4f} outside {low}..{high}")
    repeats = all(len({json.dumps({k: v for k, v in r.items() if k != "repeat"}, sort_keys=True)
                       for r in rows if r.get("scenario") == s}) == 1 for s in EXPECTED)
    return problems, repeats


class Sandbox:
    """No network, private /tmp and /run, and an empty home kept inside the disposable directory."""

    def __init__(self, work, readonly=(), private_copies=()):
        home = Path.home()
        self.work = work
        # Tools resolve their per-user folders only when these exist; Unreal otherwise writes into itself.
        for folder in (".config", ".cache", ".local/share", "Documents"):
            (work / "home" / folder).mkdir(parents=True, exist_ok=True)
        command = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--ro-bind", "/", "/",
                   "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", "/run",
                   "--bind", str(work / "home"), str(home)]
        for path in readonly:
            command += ["--ro-bind", str(path), str(path)]
        for path in private_copies:  # visible to the engine; its writes are discarded
            if path.is_dir():
                command += ["--overlay-src", str(path), "--tmp-overlay", str(path)]
        command += ["--bind", str(work), str(work), "--clearenv", "--setenv", "HOME", str(home),
                    "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LANG", "C.UTF-8", "--"]
        self.prefix = command

    def run(self, argv, timeout, log):
        started = time.monotonic()
        with open(self.work / log, "wb") as out:
            process = subprocess.Popen(self.prefix + [str(a) for a in argv], stdin=subprocess.DEVNULL,
                                       stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                code = process.wait(timeout)
            except subprocess.TimeoutExpired:
                code = None
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)  # ends the PID namespace and every child
                    process.wait()
        text = (self.work / log).read_text(errors="replace")
        return code, text, round(time.monotonic() - started, 1)


def report(code, text, seconds, work):
    rows = [json.loads(found) for found in EVIDENCE.findall(text)]
    if code is None:
        return {"status": "timeout", "seconds": seconds, "observations": rows}
    problems, repeats = judge(rows)
    result = {"status": "passed" if code == 0 and not problems else "failed", "exit_code": code,
              "seconds": seconds, "repeat_identical": repeats, "problems": problems, "observations": rows}
    if result["status"] == "failed":
        tail = [line for line in text.splitlines() if re.search(r"(?i)error|exception|fatal", line)][-12:]
        result["log_excerpt"] = [line.replace(str(work), "<work>").replace(str(Path.home()), "<home>")
                                 for line in tail]
    return result


def godot(binary, work, timeout):
    project = work / "project"
    project.mkdir()
    engine = work / "godot"
    shutil.copy2(binary, engine)
    (project / "project.godot").write_text('config_version=5\n\n[application]\nconfig/name="smoke"\n')
    shutil.copy(HERE / "godot_playtest.gd", project / "playtest.gd")
    box = Sandbox(work)
    _, version, _ = box.run([engine, "--version"], 30, "version.log")
    code, text, seconds = box.run([engine, "--headless", "--fixed-fps", "60", "--path", project,
                                   "--script", "res://playtest.gd"], timeout, "run.log")
    return {"version": version.strip().splitlines()[-1], **report(code, text, seconds, work)}


def unity(binary, work, timeout):
    editor = Path(binary).resolve()
    install = editor.parents[1]  # <version>/Editor/Unity
    project = work / "project"
    (project / "Assets/Editor").mkdir(parents=True)
    (project / "Packages").mkdir()
    # An existing-project marker stops the editor adding its new-project packages from the registry.
    (project / "ProjectSettings").mkdir()
    (project / "ProjectSettings/ProjectVersion.txt").write_text(f"m_EditorVersion: {install.name}\n")
    (project / "Packages/manifest.json").write_text(
        json.dumps({"dependencies": {"com.unity.modules.physics": "1.0.0"}}))
    shutil.copy(HERE / "UnityPlaytest.cs", project / "Assets/Editor/UnityPlaytest.cs")
    home = Path.home()
    box = Sandbox(work, readonly=[install], private_copies=[home / ".config/unity3d",
                                                           home / ".local/share/unity3d"])
    code, text, seconds = box.run([editor, "-batchmode", "-nographics", "-quit", "-projectPath", project,
                                   "-executeMethod", "UnityPlaytest.Run", "-logFile", "-"],
                                  timeout, "run.log")
    result = {"version": install.name, **report(code, text, seconds, work)}
    if result["status"] == "failed" and re.search(r"(?i)no valid (unity editor )?license|license.*not found",
                                                  text):
        result["status"] = "unsupported"
        result["reason"] = "the editor found no usable licence offline"
    return result


def unreal(root, work, timeout):
    root = Path(root).resolve()
    build = json.loads((root / "Engine/Build/Build.version").read_text())
    version = "{MajorVersion}.{MinorVersion}.{PatchVersion} changelist {Changelist}".format(**build)
    project = work / "project"
    source = project / "Source/Smoke"
    source.mkdir(parents=True)
    descriptor = project / "Smoke.uproject"
    descriptor.write_text(json.dumps({"FileVersion": 3, "DisableEnginePluginsByDefault": True,
                                      "Modules": [{"Name": "Smoke", "Type": "Runtime",
                                                   "LoadingPhase": "Default"}]}))
    for target, kind in (("Smoke", "Game"), ("SmokeEditor", "Editor")):
        (project / f"Source/{target}.Target.cs").write_text(
            "using UnrealBuildTool;\n"
            f"public class {target}Target : TargetRules\n{{\n"
            f"    public {target}Target(TargetInfo Target) : base(Target)\n    {{\n"
            f"        Type = TargetType.{kind};\n"
            "        DefaultBuildSettings = BuildSettingsVersion.Latest;\n"
            "        IncludeOrderVersion = EngineIncludeOrderVersion.Latest;\n"
            '        ExtraModuleNames.Add("Smoke");\n    }\n}\n')
    for name, destination in (("UnrealSmoke.Build.cs", "Smoke.Build.cs"),
                              ("UnrealSmoke.cpp", "Smoke.cpp"),
                              ("UnrealPlaytestCommandlet.h", "PlaytestCommandlet.h")):
        shutil.copy(HERE / name, source / destination)
    box = Sandbox(work, readonly=[root])
    code, text, built = box.run([root / "Engine/Build/BatchFiles/Linux/Build.sh", "SmokeEditor", "Linux",
                                 "Development", f"-Project={descriptor}", "-NoHotReload", "-NoUBA",
                                 "-MaxParallelActions=8"], timeout, "build.log")
    if code != 0:
        failed = report(code, text, built, work)
        return {"version": version, **failed, "stage": "build"}
    code, text, seconds = box.run([root / "Engine/Binaries/Linux/UnrealEditor-Cmd", descriptor,
                                   "-run=Playtest", "-unattended", "-nullrhi", "-nosplash", "-nosound",
                                   "-stdout", "-FullStdOutLogOutput", "-ddc=InstalledNoZenLocalFallback"],
                                  timeout, "run.log")
    # The commandlet's exit code covers the scenario only, so keep the engine's own errors visible.
    errors = sorted({line.split("]", 2)[-1] for line in text.splitlines()
                     if re.match(r"\[[^]]+\]\[[ \d]+\]\w+: Error:", line)})
    return {"version": version, "build_seconds": built, **report(code, text, seconds, work),
            "engine_errors": [e.replace(str(work), "<work>").replace(str(Path.home()), "<home>")
                              for e in errors]}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--godot", help="Godot 4 executable")
    parser.add_argument("--unity", help="Unity editor executable, <version>/Editor/Unity")
    parser.add_argument("--unreal", help="Installed Unreal Engine directory")
    parser.add_argument("--timeout", type=int, default=600, help="seconds per engine process")
    parser.add_argument("--work-parent", default=str(Path.home() / ".cache"),
                        help="real disk directory for the disposable projects")
    parser.add_argument("--keep", action="store_true", help="keep the project and logs; they may hold "
                        "account and machine details, so do not share or commit them")
    args = parser.parse_args()
    if sys.platform != "linux" or not shutil.which("bwrap"):
        print("Unsupported host: this smoke check needs Linux and bubblewrap.", file=sys.stderr)
        return 3
    results = {}
    for name, runner in (("godot", godot), ("unity", unity), ("unreal", unreal)):
        path = getattr(args, name)
        if not path:
            results[name] = {"status": "not_requested"}
            continue
        if not Path(path).exists():
            results[name] = {"status": "unsupported", "reason": "the given path does not exist"}
            continue
        Path(args.work_parent).mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=f"engine-smoke-{name}-", dir=args.work_parent)).resolve()
        try:
            results[name] = runner(path, work, args.timeout)
        except (OSError, ValueError, KeyError, IndexError) as error:
            results[name] = {"status": "failed", "reason": type(error).__name__}
        finally:
            if args.keep:
                print(f"kept: {work}", file=sys.stderr)
            else:
                shutil.rmtree(work, ignore_errors=True)
    print(json.dumps(results, indent=2))
    return 0 if all(r["status"] in ("passed", "not_requested") for r in results.values()) else 1


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main())
