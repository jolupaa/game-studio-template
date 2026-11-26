"""Comprueba un ensayo LIVE.md terminado consultando Git, los archivos y Orca."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from configuration import load_config
from orchestration import call, git, inventory, native_job


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def verify(root, run):
    team, _ = load_config(root)
    tasks, workers = inventory(root, run)
    by_role = {}
    for task in tasks.values():
        job = native_job(task)
        role = job["role"]
        require(role not in by_role and task["status"] == "completed", f"Tarea duplicada o incompleta: {role}")
        guide = (root / team[role]["instructions"]).read_text(encoding="utf-8")
        require(guide in task["spec"], f"Faltan las instrucciones de {role} en el spec de Orca.")
        by_role[role] = task
    require(set(by_role) == {"artist", "designer", "developer", "qa"}, "Se requieren cuatro especialistas.")
    expected = {"artist": set(), "designer": set(), "developer": {"designer", "artist"}, "qa": {"developer"}}
    evidence = {}
    worktrees = set()
    for role, prereqs in expected.items():
        task = by_role[role]
        require({by_role[r]["id"] for r in prereqs} == set(json.loads(task["deps"])), f"Grafo incorrecto: {role}")
        attempts = [w for w in workers if w["taskId"] == task["id"]]
        require(len(attempts) == 1, f"Expected one native dispatch for {role}, found {len(attempts)}.")
        worker = attempts[0]
        require(worker.get("state") == "succeeded", f"The dispatch for {role} did not succeed.")
        require(worker["terminalState"] == "released", f"Worker retenido: {role}")
        worktrees.add(worker["workspace"])
        detail = call(root, "orchestration", "worker-show", "--dispatch", worker["dispatchId"], "--full")
        launch = detail["worker"]["startOptions"]["launch"]["effective"]
        evidence[role] = {"status": task["status"], "terminal": worker["terminalState"],
                          "model": launch.get("model"), "effort": launch.get("effort")}
        require(launch.get("agent") == team[role]["provider"] and launch.get("model") == team[role]["model"]
                and launch.get("effort") == team[role]["effort"],
                f"El recibo de modelo o esfuerzo no coincide para {role}.")
    require(len(worktrees) == 4, "Los cuatro especialistas deben tener worktrees distintos.")
    require(all(w["terminalState"] == "released" for w in workers), "Quedan intentos retenidos.")
    for file in ("fixture/design.txt", "fixture/art.txt", "fixture/check.py", "fixture/qa.md",
                 "studio-project/status.md"):
        git(root, "ls-files", "--error-unmatch", "--", file)
        require((root / file).stat().st_size > 0, f"Entrega vacía: {file}")
    subprocess.run([sys.executable, "-B", "fixture/check.py"], cwd=root, check=True, timeout=15)
    require(not git(root, "status", "--porcelain"), "El checkout de integración tiene cambios pendientes.")
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("run", help="ID real del Run del ensayo")
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.project.resolve(), args.run), ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError) as exc:
        sys.exit(f"Ensayo incompleto: {exc}")
