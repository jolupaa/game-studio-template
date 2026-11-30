"""Política local del estudio. Orca es el propietario de tareas, buzones y workers."""

import contextlib
import hashlib
import json
import os
import re
import shlex
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath


class StudioError(ValueError):
    pass


def call(root, *args, body=None, timeout=90):
    from configuration import orca_binary
    binary = orca_binary()
    if not binary:
        raise StudioError("No se encontró la CLI de Orca. Configura ORCA_CLI_COMMAND.")
    proc = subprocess.run(
        [binary, *args, "--environment", "local", "--json"], cwd=root, input=body,
        capture_output=True, text=True, timeout=timeout,
    )
    try:
        doc = json.loads(proc.stdout)
    except ValueError:
        raise StudioError(proc.stderr.strip() or "Orca no devolvió un recibo JSON.") from None
    if proc.returncode or not doc.get("ok"):
        raise StudioError(json.dumps(doc, ensure_ascii=False))
    return doc["result"]


def git(root, *args):
    proc = subprocess.run(["git", *args], cwd=root, text=True, capture_output=True, check=True)
    return proc.stdout.strip()


def write_state(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


@contextlib.contextmanager
def exclusive(folder):
    """Bloqueo del sistema operativo, liberado incluso tras terminar el proceso."""
    path = folder / "coordinator.lock"
    if path.is_symlink():
        raise StudioError("El bloqueo local es un enlace.")
    with path.open("a+b") as f:
        if os.name == "nt":
            import msvcrt
            if not f.tell():
                f.write(b"0")
                f.flush()
            f.seek(0)
            lock = lambda: msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            lock = lambda: fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            lock()
        except OSError as exc:
            raise StudioError("Otra operación del director está en curso en este checkout.") from exc
        yield


FIELDS = ("title", "role", "objective", "context", "scope", "deliverables", "constraints",
          "acceptance", "verification")
PREFIX = "STUDIO/1\n"
PLAYTEST_FIELDS = ("candidate", "artifact", "artifact_sha256", "trigger", "phase")
PLAYTEST_TRIGGERS = ("mechanic", "integration", "progression", "save", "physics", "economy",
                     "multiplayer", "architecture", "release", "defect")
PLAYTEST_PHASES = ("discovery", "retest")


def concrete_path(path):
    """Una ruta relativa canónica dentro del proyecto, fuera de Git y del estado local."""
    if not isinstance(path, str):
        return False
    parts = PurePosixPath(path).parts
    return not (not parts or PureWindowsPath(path).drive or path.startswith("/") or "\\" in path
                or set(path) & set("*?[]\0") or ".." in parts or ".git" in parts
                or parts[0] == ".studio" and len(parts) > 1 and parts[1] in ("local", "state")
                or str(PurePosixPath(path)) != path or path == ".studio")


def playtest_contract(job):
    detail = job.get("playtest")
    if not isinstance(detail, dict) or set(detail) != set(PLAYTEST_FIELDS):
        raise StudioError("El rol adversarial requiere playtest con: " + ", ".join(PLAYTEST_FIELDS))
    checks = {
        "candidate": lambda v: re.fullmatch(r"[0-9a-f]{40}", v),
        "artifact": concrete_path,
        "artifact_sha256": lambda v: re.fullmatch(r"[0-9a-f]{64}", v),
        "trigger": PLAYTEST_TRIGGERS.__contains__,
        "phase": PLAYTEST_PHASES.__contains__,
    }
    for field, valid in checks.items():
        if not isinstance(detail[field], str) or not valid(detail[field]):
            raise StudioError(f"playtest.{field} no es válido: {detail[field]!r}")
    if overlaps(job["writes"], [detail["artifact"]]):
        raise StudioError("Las rutas de escritura no pueden solaparse con el artifact del candidato.")


def linked(root, path):
    """True si algún componente existente de la ruta es un enlace o sale del proyecto."""
    current = root
    for part in PurePosixPath(path).parts:
        current /= part
        if current.is_symlink():
            return True
    return not current.resolve().is_relative_to(root)


def verify_playtest(root, job):
    """Contrasta el candidato con el checkout del director en el momento de la operación."""
    detail = job["playtest"]
    sha, artifact = detail["candidate"], detail["artifact"]
    found = subprocess.run(["git", "rev-parse", "--verify", "--quiet", sha + "^{commit}"],
                           cwd=root, capture_output=True, text=True)
    if found.stdout.strip() != sha or subprocess.run(
            ["git", "merge-base", "--is-ancestor", sha, "HEAD"], cwd=root, capture_output=True).returncode:
        raise StudioError("playtest.candidate debe ser un commit incluido en la rama actual.")
    if any(linked(root, path) for path in [artifact, *job["writes"]]):
        raise StudioError("Ni el artifact ni las rutas de escritura pueden pasar por un enlace.")
    target = root / artifact
    if not target.is_file():
        raise StudioError(f"El artifact del candidato no es un fichero: {artifact}")
    digest = hashlib.sha256()
    with target.open("rb") as stream:
        while chunk := stream.read(1 << 20):
            digest.update(chunk)
    if digest.hexdigest() != detail["artifact_sha256"]:
        raise StudioError("El artifact del candidato no coincide con playtest.artifact_sha256.")


def playtest_prompt(root, job, settings):
    budget = settings.get("playtest_budget")
    if (not isinstance(budget, dict) or not budget
            or not all(type(v) is int and v > 0 for v in budget.values())):
        raise StudioError("Configura settings.playtest_budget con límites enteros positivos.")
    artifact = job["playtest"]["artifact"]
    tracked = not subprocess.run(["git", "--literal-pathspecs", "ls-files", "--error-unmatch", "--", artifact],
                                 cwd=root, capture_output=True).returncode
    where = (f"{artifact} in your worktree" if tracked else
             f"{root / artifact} (in the director's checkout; Git does not carry it to your worktree)")
    return ("\nPlaytest budget (hard limits): " + json.dumps(budget, sort_keys=True)
            + "\nFor gameplay-replay in your worktree append --budget-from " + shlex.quote(str(root))
            + " to apply the director's local settings. Honor the tighter limit if a budget changes."
            + f"\nCandidate artifact, read-only: {where}. Do not modify, rebuild or write beside it;"
            + " verify its SHA-256 before testing and run copies if the game writes next to itself.")


def contract(raw, team):
    if not isinstance(raw, dict) or set(raw) - {*FIELDS, "writes", "deps", "specialty", "playtest"}:
        raise StudioError("Contrato no reconocido. Consulta docs/ORCHESTRATION.md.")
    for field in FIELDS:
        if not isinstance(raw.get(field), str) or not raw[field].strip():
            raise StudioError(f"Falta texto en el contrato: {field}")
    if raw["role"] not in team or raw["role"] == "director":
        raise StudioError("Elige un rol especialista del equipo.")
    for field in ("writes", "deps"):
        value = raw.get(field)
        if (not isinstance(value, list) or not all(isinstance(s, str) and s for s in value)
                or len(set(value)) != len(value)):
            raise StudioError(f"{field} debe ser una lista sin duplicados.")
    for path in raw["writes"]:
        if not concrete_path(path):
            raise StudioError(f"Especifica una ruta relativa concreta de escritura: {path!r}")
    if "specialty" in raw:
        detail = raw["specialty"]
        if (not isinstance(detail, dict) or set(detail) != {"identity", "responsibility", "finish_when"}
                or not all(isinstance(x, str) and x.strip() for x in detail.values())):
            raise StudioError("El especialista temporal requiere identidad, responsabilidad y cierre.")
    if raw["role"] == "adversarial":
        playtest_contract(raw)
    elif "playtest" in raw:
        raise StudioError("Sólo el rol adversarial admite playtest.")
    return raw


def role_guide(root, role):
    guide = (root / role["instructions"]).read_text(encoding="utf-8")
    if role["skills"]:
        client = ".claude/skills" if role["provider"] == "claude" else ".agents/skills"
        guide += ("\n\n## Assigned skills\n\nUse the skills relevant to this assignment from the following list. "
                  f"Read the skill's SKILL.md under {client}/ or in your installed provider skills.\n\n"
                  + ", ".join(role["skills"]))
    return guide


def spec_text(root, job, team, settings):
    role = team[job["role"]]
    guide = role_guide(root, role)
    commit_policy = "Deliver a local commit." if (
        role["permissions"]["local_commit"] and settings["git"]["worker_commits"]
    ) else "Leave the diff in your worktree for the director to review and commit."
    return (PREFIX + json.dumps(job, ensure_ascii=False) + "\n\n" + guide
            + "\nRole permissions: " + json.dumps(role["permissions"], ensure_ascii=False)
            + (playtest_prompt(root, job, settings) if "playtest" in job else "")
            + "\nWork in the assigned worktree. The writes list defines your write scope. An empty list means read-only."
            + " The director handles all agent launches. For changed files: " + commit_policy
            + " Report to the director with worker_done using the real IDs from your Orca dispatch.")


def native_job(task):
    spec = task.get("spec", "")
    if not spec.startswith(PREFIX):
        raise StudioError(f"Tarea externa {task['id']}. Inspecciónala en Orca antes de despachar.")
    return json.loads(spec.split("\n", 2)[1])


def overlaps(left, right):
    return any(a == b or a in b.parents or b in a.parents
               for x in left for y in right
               for a, b in [(PurePosixPath(x.casefold()), PurePosixPath(y.casefold()))])


def settled(worker):
    return (worker.get("outcome") or worker.get("state")) in ("succeeded", "failed", "cancelled", "stopped")


def inventory(root, run):
    tasks = call(root, "orchestration", "task-list", "--run", run, "--full")["tasks"]
    workers = []
    cursor = []
    while True:
        page = call(root, "orchestration", "worker-list", "--run", run, "--limit", "100", *cursor)
        workers.extend(page["workers"])
        if not page.get("nextCursor"):
            break
        cursor = ["--cursor", page["nextCursor"]]
    return {t["id"]: t for t in tasks}, workers


def eligible(task, tasks, workers, team, settings, retry):
    job = contract(native_job(task), team)
    if any(tasks.get(dep, {}).get("status") != "completed" for dep in job["deps"]):
        raise StudioError("Hay dependencias sin completar.")
    attempts = [w for w in workers if w["taskId"] == task["id"]]
    if retry:
        # Orca lists attempts newest first. Settled tasks may omit dispatch_id.
        stopped = task["status"] == "blocked" and attempts and attempts[0].get("state") == "stopped"
        if (not (task["status"] == "failed" or stopped) or not attempts or retry != attempts[0].get("dispatchId")
                or len(attempts) > settings["max_retries"] or any(not settled(w) for w in attempts)):
            raise StudioError("Reintento sin fallo confirmado, Dispatch incorrecto o límite agotado.")
    elif task["status"] not in ("ready", "pending") or attempts:
        raise StudioError("La tarea ya se inició o tiene un bloqueo nativo.")
    active = [w for w in workers if not settled(w)]
    if len(active) >= settings["max_workers"]:
        raise StudioError("Límite de workers del estudio alcanzado.")
    others = [native_job(tasks[w["taskId"]]) for w in active]
    if sum(x["role"] == job["role"] for x in others) >= team[job["role"]]["max_instances"]:
        raise StudioError("Límite de instancias del rol alcanzado.")
    if any(overlaps(x["writes"], job["writes"]) for x in others):
        raise StudioError("Otro worker tiene reservada una ruta de escritura solapada.")
    return job


def local_project(root, settings):
    if not (root / ".studio/managed.json").is_file():
        raise StudioError("Inicializa o instala el estudio en el proyecto antes de coordinarlo.")
    folder = root / settings["state_dir"]
    if folder.resolve() != folder or not folder.is_relative_to(root / ".studio"):
        raise StudioError("Ruta de estado local fuera de .studio o con enlaces.")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "session.json"
    if path.is_symlink():
        raise StudioError("El estado local es un enlace.")
    if subprocess.run(["git", "check-ignore", "-q", "--", str(path)], cwd=root).returncode:
        raise StudioError("Git debe ignorar el fichero de estado antes de iniciar el director.")
    return path


def workspace(root):
    w = call(root, "worktree", "show", "--worktree", "path:" + str(root))["worktree"]
    if Path(w["path"]).resolve() != root:
        raise StudioError("El workspace devuelto por Orca corresponde a otro checkout.")
    return w


def model_args(root, role):
    from configuration import validate_launch
    validate_launch(root, role["provider"], role["model"], role["effort"])
    args = ["--agent", role["provider"], "--model", role["model"]]
    if role["effort"]:
        args += ["--effort", role["effort"]]
    return args


def summary(root, run, settings):
    tasks, workers = inventory(root, run)
    now = datetime.now(timezone.utc)
    rows = []
    for task in tasks.values():
        start = datetime.fromisoformat(task["created_at"].replace("Z", "+00:00")).replace(tzinfo=timezone.utc)
        end = task.get("completed_at")
        finish = datetime.fromisoformat(end.replace("Z", "+00:00")).replace(tzinfo=timezone.utc) if end else now
        age = max(0, int((finish - start).total_seconds()))
        rows.append({"id": task["id"], "title": task["task_title"], "status": task["status"],
                     "age_seconds": age, "attempts": sum(w["taskId"] == task["id"] for w in workers),
                     "overdue": not end and age >= settings["task_timeout_minutes"] * 60})
    return {"run": run, "tasks": rows, "workers": workers,
            "git_worktrees": git(root, "worktree", "list", "--porcelain"),
            "git_status": git(root, "status", "--short", "--branch")}


def operate(args, root, team, settings):
    action = args.command
    if action == "start":
        local_project(root, settings)
        guide = role_guide(root, team["director"])
        prompt = ("Act as the studio director. Read AGENTS.md and .studio/protocols/orchestration.md. "
                  "Check status, project memory, and the effective configuration before delegating.\n" + guide)
        if args.objective:
            prompt += "\n\nOwner's assignment for this session:\n" + args.objective
        if args.prompt_only:
            return {"prompt": prompt}
        w = workspace(root)
        return call(root, "agent", "launch", "--worktree", "id:" + w["id"],
                    *model_args(root, team["director"]), "--prompt", prompt)
    if action == "status" and not (root / settings["state_dir"] / "session.json").exists():
        runtime = call(root, "status")["runtime"]
        return {"run": None, "reachable": runtime["reachable"], "version": runtime.get("appVersion"),
                "git_status": git(root, "status", "--short", "--branch")}
    path = local_project(root, settings)
    with exclusive(path.parent):
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        def persist(**values):
            state.update(values)
            write_state(path, state)
        run = state.get("run")
        if action == "run":
            if state:
                raise StudioError("Existe una ejecución local. Usa resume o finish.")
            w = workspace(root)
            objective = f"{args.objective} [estudio {uuid.uuid4().hex[:12]}]"
            marker = {"release_candidate": True} if getattr(args, "release_candidate", False) else {}
            persist(objective=objective, workspace=w["id"], run=None, **marker)
            receipt = call(root, "orchestration", "run-create", "--objective", objective)
            persist(run=receipt["runId"])
            return receipt
        if action == "resume" and state and not run:
            candidate = (call(root, "orchestration", "run-show", "--id", args.adopt)
                         if args.adopt else call(root, "orchestration", "run-current"))
            if candidate.get("objective") != state["objective"] or not candidate.get("runId"):
                raise StudioError("Contrasta el objetivo local con run-list y usa resume --adopt ID.")
            run = candidate["runId"]
            persist(run=run)
        if not run:
            raise StudioError("Este checkout no tiene una ejecución registrada.")
        if action == "status":
            return summary(root, run, settings)
        w = workspace(root)
        if w["id"] != state["workspace"]:
            raise StudioError("La ejecución pertenece a otro workspace.")
        if action == "resume":
            call(root, "orchestration", "run-show", "--id", run)
            call(root, "orchestration", "run-use", "--id", run)
            return summary(root, run, settings)
        current = call(root, "orchestration", "run-current")
        if current.get("runId") != run:
            raise StudioError("Este director debe volver a vincularse con resume.")
        tasks, workers = inventory(root, run)
        if action == "task":
            job = contract(json.loads(args.file.read_text(encoding="utf-8")), team)
            if any(dep not in tasks for dep in job["deps"]):
                raise StudioError("Dependencia ajena a la ejecución.")
            if "playtest" in job:
                verify_playtest(root, job)
            spec = spec_text(root, job, team, settings)
            for old in tasks.values():
                if old["spec"] == spec:
                    return {"taskId": old["id"], "reused": True}
                if old["task_title"] == job["title"]:
                    raise StudioError("El título ya identifica otro contrato. Revisa la tarea existente.")
            return call(root, "orchestration", "task-create", "--run", run, "--spec-file", "-",
                        "--task-title", job["title"], "--display-name", team[job["role"]]["name"],
                        "--deps", json.dumps(job["deps"]), body=spec)
        if action == "dispatch":
            if args.task_id not in tasks:
                raise StudioError("ID de tarea ajeno a la ejecución.")
            job = eligible(tasks[args.task_id], tasks, workers, team, settings, args.retry_of)
            role = team[job["role"]]
            if job["writes"] and not role["permissions"]["workspace_write"]:
                raise StudioError("El rol seleccionado tiene permiso de sólo lectura.")
            if args.retry_of:
                detail = call(root, "orchestration", "worker-show", "--dispatch", args.retry_of, "--full")
                ended = detail["dispatch"].get("completedAt")
                if not ended or seconds_since(ended) < settings["retry_backoff_seconds"]:
                    raise StudioError("Espera el intervalo configurado tras el fallo confirmado.")
            branch = git(root, "symbolic-ref", "--short", "HEAD")
            if git(root, "status", "--porcelain", "--untracked-files=normal"):
                raise StudioError("Confirma los cambios del proyecto antes de ramificar el trabajo.")
            if "playtest" in job:
                verify_playtest(root, job)
            retry_args = ["--retry-of", args.retry_of] if args.retry_of else []
            return call(root, "orchestration", "worker-start", "--run", run, "--task", args.task_id,
                        "--worktree", "new-top-level", "--repo", "id:" + w["repoId"],
                        "--base-branch", branch, "--name", f"{job['role']}-{args.task_id}-{len(workers)}",
                        "--setup", "inherit", *model_args(root, role), *retry_args, timeout=240)
        if action == "supervise":
            receipts = []
            for worker in workers:
                if not settled(worker):
                    did = worker["dispatchId"]
                    detail = call(root, "orchestration", "worker-show", "--dispatch", did, "--full")
                    started = detail["dispatch"].get("dispatchedAt")
                    if started and seconds_since(started) >= settings["task_timeout_minutes"] * 60:
                        receipts.append(call(root, "orchestration", "worker-stop", "--dispatch", did))
            return {"stops": receipts, **summary(root, run, settings)}
        if action == "release":
            row = next((v for v in workers if v["dispatchId"] == args.dispatch_id), None)
            if not row or not settled(row):
                raise StudioError("Sólo se liberan workers confirmados como finalizados en este Run.")
            if row["terminalState"] == "released":
                return {"dispatchId": args.dispatch_id, "terminalState": "released"}
            return call(root, "orchestration", "worker-release", "--dispatch", args.dispatch_id)
        if action == "finish":
            manifest = getattr(args, "release_manifest", None)
            if state.get("release_candidate") and not manifest:
                raise StudioError("Este Run es un candidato de release: usa finish --release MANIFEST RECORD.")
            if (any(t["status"] not in ("completed", "failed") for t in tasks.values())
                    or any(not settled(v) or v["terminalState"] != "released" for v in workers)):
                raise StudioError("Quedan tareas, workers o liberaciones pendientes.")
            if not args.record.is_file() or not args.record.resolve().is_relative_to(root / settings["project_dir"]):
                raise StudioError("Registra el resultado verificado en la memoria del proyecto.")
            git(root, "ls-files", "--error-unmatch", "--", str(args.record.resolve()))
            if git(root, "status", "--short", "--", str(args.record.resolve())):
                raise StudioError("Confirma el registro de entrega en Git.")
            released = {}
            if manifest:
                import release_gate  # Importa este módulo, por eso se carga aquí.
                release_gate.require(root, manifest, run=run, project_dir=settings["project_dir"])
                released = {"release": manifest.as_posix()}
            archive = path.parent / f"{run}.json"
            os.replace(path, archive)
            return {"run": run, "closed_locally": True, "record": str(args.record), **released}
    raise StudioError("Operación desconocida.")


def seconds_since(timestamp):
    instant = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - instant).total_seconds()


def register(sub):
    start = sub.add_parser("start", help="Abrir el director en Orca")
    start.add_argument("--prompt-only", action="store_true")
    start.add_argument("--objective", help="Primer encargo explícito del propietario")
    run = sub.add_parser("run", help="Crear y vincular un Run de Orca")
    run.add_argument("objective")
    run.add_argument("--release-candidate", action="store_true",
                     help="Exigir el control de release al cerrar este Run")
    sub.add_parser("task", help="Registrar un contrato y sus dependencias").add_argument("file", type=Path)
    dispatch = sub.add_parser("dispatch", help="Lanzar un especialista supervisado")
    dispatch.add_argument("task_id")
    dispatch.add_argument("--retry-of")
    sub.add_parser("status", help="Consultar Git y la ejecución real")
    sub.add_parser("supervise", help="Detener intentos que superaron su plazo y reconciliar")
    sub.add_parser("resume", help="Reconciliar y vincular este director").add_argument("--adopt")
    sub.add_parser("release", help="Liberar un Dispatch finalizado").add_argument("dispatch_id")
    finish = sub.add_parser("finish", help="Cerrar el seguimiento local tras la entrega")
    finish.add_argument("record", type=Path)
    finish.add_argument("--release", dest="release_manifest", type=Path, metavar="MANIFEST",
                        help="Superar el control de release de este manifiesto antes de archivar")
