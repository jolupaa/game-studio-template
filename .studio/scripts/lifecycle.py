"""Inicialización, instalación y actualización de la plantilla del estudio."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile


SOURCE = Path(__file__).resolve().parents[2]
MANIFEST = ".studio/managed.json"
PENDING = ".studio/lifecycle-pending"
LOCAL = (".studio/local", ".studio/state")
SEEDS = {"VERSION", "CHANGELOG.md", "README.md", "AGENTS.md", "orca.yaml", ".gitignore"}
STUDIO_DIRS = {"scripts", "tests", "templates", "agents", "workflows", "integrations", "protocols"}
STUDIO_FILES = {".studio/team.yaml", ".studio/settings.yaml"}
REQUIRED = STUDIO_FILES | {".studio/scripts/studio.py", ".studio/scripts/lifecycle.py"}
TEXT_EXTENSIONS = {".md", ".txt", ".yaml", ".yml", ".json", ".py", ".toml", ".ini", ".cfg", ".sh", ".ps1"}
IGNORE_ENTRIES = {b"/.studio/local/", b"/.studio/state/"}
IGNORE_RULES = b"# Estado local del estudio\n/.studio/local/\n/.studio/state/\n"
GIT_ENV = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


class LifecycleError(Exception):
    pass


@dataclass(frozen=True)
class File:
    content: bytes
    mode: int = 0o644

    def digest(self) -> str:
        return hashlib.sha256(self.content).hexdigest()


@dataclass(frozen=True)
class Change:
    name: str
    before: File | None
    after: File | None


def git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(root), *args], env=GIT_ENV, capture_output=True,
    )
    if check and result.returncode:
        detail = os.fsdecode(result.stderr).strip()
        raise LifecycleError(f"Git ({args[0]}) devolvió el código {result.returncode}. {detail}")
    return result


def inspect_path(path: Path) -> os.stat_result | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise LifecycleError(f"Se encontró un enlace o punto de reanálisis en {path}")
    return info


def validate_dirs(path: Path) -> None:
    for parent in (*reversed(path.parents), path):
        info = inspect_path(parent)
        if info is not None and not stat.S_ISDIR(info.st_mode):
            raise LifecycleError(f"Se esperaba un directorio en {parent}")


def read_file(path: Path) -> File | None:
    validate_dirs(path.parent)
    info = inspect_path(path)
    if info is None:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise LifecycleError(f"Se esperaba un archivo normal en {path}")
    return File(path.read_bytes(), stat.S_IMODE(info.st_mode))


def repository_root(path: Path) -> bool:
    marker = inspect_path(path / ".git")
    if marker is None:
        return False
    result = git(path, "rev-parse", "--show-toplevel")
    if Path(os.fsdecode(result.stdout.rstrip(b"\n"))).resolve() != path:
        raise LifecycleError(f"Git usa otra raíz de trabajo para {path}.")
    return True


def distributed(name: str) -> bool:
    parts = name.split("/")
    if name in SEEDS or name in STUDIO_FILES:
        return True
    if not (
        parts[0] == "docs" and len(parts) >= 2
        or parts[0] == ".studio" and len(parts) >= 3 and parts[1] in STUDIO_DIRS
    ):
        return False
    for part in parts[1:]:
        lower = part.casefold()
        if (
            lower.startswith(".")
            or lower in {"__pycache__", "__pypackages__", "node_modules"}
            or lower.endswith((".pyc", ".pyo"))
        ):
            return False
        if (
            not part or part.endswith((" ", "."))
            or re.search(r'[<>:"\\|?*\x00-\x1f]', part)
            or re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])", part.split(".")[0])
        ):
            return False
    return True


def normalized_version(value: object) -> tuple[int, ...]:
    component = r"(?:0|[1-9][0-9]{0,8})"
    if not isinstance(value, str) or not re.fullmatch(rf"{component}(?:\.{component}){{2}}", value):
        raise LifecycleError(f"Versión inválida {value!r}. Usa el formato X.Y.Z.")
    return tuple(int(part) for part in value.split("."))


def distribution() -> tuple[str, dict[str, File]]:
    if not repository_root(SOURCE):
        raise LifecycleError("Ejecuta este comando desde un checkout Git de la plantilla.")
    if read_file(SOURCE / MANIFEST) is not None:
        raise LifecycleError("Usa un checkout de la plantilla como fuente. Este checkout es un proyecto instalado.")
    entries = git(SOURCE, "ls-tree", "-rz", "--full-tree", "HEAD").stdout.split(b"\0")
    files = {}
    seen = set()
    for entry in filter(None, entries):
        metadata, raw_name = entry.split(b"\t", 1)
        name = raw_name.decode("utf-8")
        if name == MANIFEST:
            raise LifecycleError("El HEAD de la fuente contiene un proyecto instalado.")
        if not distributed(name):
            continue
        mode, kind, object_id = metadata.decode("ascii").split()
        if kind != "blob" or mode not in {"100644", "100755"}:
            raise LifecycleError(f"La plantilla contiene una entrada incompatible en {name}")
        key = name.casefold()
        if key in seen:
            raise LifecycleError(f"La plantilla contiene rutas equivalentes en {name}")
        seen.add(key)
        files[name] = File(git(SOURCE, "cat-file", "blob", object_id).stdout, int(mode[-3:], 8))
    missing = (REQUIRED | SEEDS) - files.keys()
    if missing:
        raise LifecycleError(f"Faltan archivos de distribución en HEAD: {', '.join(sorted(missing))}")
    version = files["VERSION"].content.decode("ascii").strip()
    normalized_version(version)
    return version, files


def unique_keys(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise LifecycleError(f"Clave repetida en {MANIFEST}: {key}")
        result[key] = value
    return result


def read_manifest(marker: File) -> tuple[str, dict[str, str]]:
    data = json.loads(marker.content, object_pairs_hook=unique_keys)
    if not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != 1:
        raise LifecycleError(f"Formato desconocido en {MANIFEST}")
    version = data.get("version")
    normalized_version(version)
    files = data.get("files")
    if not isinstance(files, dict) or not REQUIRED.issubset(files):
        raise LifecycleError(f"Lista de archivos inválida en {MANIFEST}")
    seen = set()
    for name, digest in files.items():
        key = name.casefold()
        if (
            not distributed(name) or name in SEEDS or key in seen
            or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
        ):
            raise LifecycleError(f"Entrada inválida en {MANIFEST}: {name!r}")
        seen.add(key)
    return version, files


def detect_engine(root: Path, tracked: set[str]) -> str:
    paths = tracked | {str(path.relative_to(root).as_posix()) for path in root.glob("*.uproject")}
    for name in ("project.godot", "ProjectSettings/ProjectVersion.txt", "Packages/manifest.json"):
        path = root / name
        if not path.is_symlink() and path.is_file():
            paths.add(name)
    engines = []
    if any(name.casefold().endswith(".uproject") for name in paths):
        engines.append("Unreal Engine")
    if any(name.endswith("ProjectSettings/ProjectVersion.txt") for name in paths) or (
        "Packages/manifest.json" in paths and (root / "Assets").is_dir()
    ):
        engines.append("Unity")
    if any(Path(name).name == "project.godot" for name in paths):
        engines.append("Godot")
    if len(engines) > 1:
        return f"To be confirmed ({', '.join(engines)})"
    return engines[0] if engines else "To be confirmed"


def protected_ignore(current: File | None, source: File) -> File:
    base = current if current is not None else source
    content = base.content
    if not content.endswith(IGNORE_RULES):
        separator = b"\n" if content and not content.endswith(b"\n") else b""
        content += separator + IGNORE_RULES
    return File(content, base.mode)


def crlf_checkout(name: str, file: File | None) -> bool:
    if file is None or Path(name).suffix.casefold() not in TEXT_EXTENSIONS:
        return False
    content = file.content
    return b"\0" not in content and b"\r\n" in content and b"\n" not in content.replace(b"\r\n", b"")


def plan_files(
    root: Path, version: str, files: dict[str, File], marker: File | None,
    engine: str, tracked: set[str],
) -> tuple[list[Change], list[str]]:
    changes = []
    messages = []
    old = {}
    if marker is not None:
        previous, old = read_manifest(marker)
        if normalized_version(version) < normalized_version(previous):
            raise LifecycleError(f"La versión {version} es anterior a la instalada ({previous}).")

    incoming = {name: file for name, file in files.items() if name not in SEEDS}
    aliases = {name.casefold(): name for name in old}
    conflicts = []
    for name in sorted(set(old) | set(incoming)):
        if aliases.get(name.casefold(), name) != name:
            conflicts.append(f"{name}: cambio de mayúsculas o minúsculas en la ruta")
            continue
        current = read_file(root / name)
        current_hashes = {current.digest()} if current is not None else {None}
        uses_crlf = crlf_checkout(name, current)
        if current is not None and uses_crlf:
            current_hashes.add(hashlib.sha256(current.content.replace(b"\r\n", b"\n")).hexdigest())
        base_hash = old.get(name)
        new_file = incoming.get(name)
        new_hash = new_file.digest() if new_file is not None else None
        if new_hash in current_hashes:
            continue
        if base_hash == new_hash:
            messages.append(f"Conservar cambio local en {name}")
        elif base_hash not in current_hashes or (name not in old and name in tracked):
            conflicts.append(f"{name}: el proyecto y la plantilla tienen contenidos distintos")
        else:
            if current is not None and new_file is not None:
                content = new_file.content
                if uses_crlf and b"\r" not in content and b"\0" not in content:
                    content = content.replace(b"\n", b"\r\n")
                new_file = File(content, current.mode)
            changes.append(Change(name, current, new_file))

    if conflicts:
        raise LifecycleError("Conflictos sin resolver:\n  " + "\n  ".join(conflicts))

    current = read_file(root / ".gitignore")
    has_rules = current is not None and IGNORE_ENTRIES.issubset(current.content.splitlines())
    ignore = current if has_rules and local_state_ignored(root) else protected_ignore(current, files[".gitignore"])
    if current != ignore:
        changes.insert(0, Change(".gitignore", current, ignore))
    if marker is None:
        for name in sorted(SEEDS - {".gitignore"}):
            current = read_file(root / name)
            if current is None and name not in tracked:
                changes.append(Change(name, None, files[name]))
            else:
                messages.append(f"Conservar {name} del proyecto")
        memory = {
            "studio-project/brief.md": "# Project brief\n\nDescribe the intended player experience, audience, platforms, scope, constraints, and first testable milestone.\n",
            "studio-project/status.md": f"# Project status\n\n- Engine: {engine}\n",
        }
        for name, content in memory.items():
            if read_file(root / name) is None and name not in tracked:
                changes.append(Change(name, None, File(content.encode("utf-8"))))

    data = {"schema": 1, "version": version, "files": {name: file.digest() for name, file in incoming.items()}}
    manifest = (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if marker is None or marker.content != manifest:
        changes.append(Change(MANIFEST, marker, File(manifest, marker.mode if marker else 0o644)))
    return changes, messages


def make_dirs(directory: Path, created: list[Path]) -> None:
    validate_dirs(directory)
    for parent in (*reversed(directory.parents), directory):
        if inspect_path(parent) is None:
            parent.mkdir()
            created.append(parent)


def write_file(path: Path, value: File | None) -> None:
    if value is None:
        path.unlink()
        return
    fd, name = tempfile.mkstemp(prefix=".studio-write-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(value.content)
            output.flush()
            os.fsync(output.fileno())
        temporary.chmod(value.mode)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def local_state_ignored(root: Path) -> bool:
    return all(
        git(root, "check-ignore", "--no-index", "-q", "--", f"{name}/", check=False).returncode == 0
        for name in LOCAL
    )


def apply_plan(root: Path, changes: list[Change], new_repo: bool) -> None:
    created = []
    applied = []
    locked = False
    initializing_git = False
    pending = root / PENDING
    try:
        make_dirs(pending.parent, created)
        pending.mkdir()
        locked = True
        for change in changes:
            path = root / change.name
            if read_file(path) != change.before:
                raise LifecycleError(f"{change.name} cambió mientras se preparaba la operación.")
            if change.name == MANIFEST:
                if new_repo:
                    if inspect_path(root / ".git") is not None:
                        raise LifecycleError("Apareció un repositorio Git durante la operación.")
                    initializing_git = True
                    git(root, "init", "--quiet", "--template=")
                if not local_state_ignored(root):
                    raise LifecycleError("Git debe ignorar .studio/local/ y .studio/state/. Revisa las exclusiones.")
            make_dirs(path.parent, created)
            write_file(path, change.after)
            applied.append(change)
        if not changes or changes[-1].name != MANIFEST:
            if not local_state_ignored(root):
                raise LifecycleError("Git debe ignorar .studio/local/ y .studio/state/. Revisa las exclusiones.")
    except (OSError, LifecycleError, KeyboardInterrupt) as error:
        try:
            for change in reversed(applied):
                path = root / change.name
                now = read_file(path)
                expected = change.after
                if (now is None) != (expected is None) or (now and now.content != expected.content):
                    raise LifecycleError(f"{change.name} cambió durante la restauración.")
                write_file(path, change.before)
            if initializing_git and inspect_path(root / ".git") is not None:
                shutil.rmtree(root / ".git")
            if locked:
                pending.rmdir()
            for directory in reversed(created):
                if directory.exists() and not any(directory.iterdir()):
                    directory.rmdir()
        except (OSError, LifecycleError) as rollback:
            raise LifecycleError(
                f"Operación interrumpida ({error}). Restauración incompleta ({rollback}). Revisa {pending}."
            ) from error
        if isinstance(error, KeyboardInterrupt):
            raise LifecycleError("Operación interrumpida. Se restauraron los cambios aplicados.") from error
        raise
    pending.rmdir()


def print_changes(changes: list[Change]) -> None:
    bulk = {prefix: 0 for prefix in (".studio/integrations/skill-packs/", ".claude/skills/", ".agents/skills/")}
    for change in changes:
        group = next((prefix for prefix in bulk if change.name.startswith(prefix)), None)
        if group:
            bulk[group] += 1
        else:
            action = "Retirar" if change.after is None else "Crear" if change.before is None else "Actualizar"
            print(f"{action} {change.name}")
    for prefix, count in bulk.items():
        if count:
            print(f"{prefix}: {count} skill files to install or update")


def run(args: argparse.Namespace) -> int:
    try:
        target = Path(args.target).expanduser() if args.target is not None else Path.cwd()
        if not target.is_absolute():
            target = Path.cwd() / target
        validate_dirs(target)
        root = target.resolve()
        same_root = root == SOURCE
        if same_root and (args.operation != "init" or args.target is None):
            raise LifecycleError("El checkout de la plantilla requiere «init .» con destino explícito.")
        if not same_root and (root.is_relative_to(SOURCE) or SOURCE.is_relative_to(root)):
            raise LifecycleError("El destino debe estar separado del checkout de la plantilla.")
        if inspect_path(root / ".studio") is not None:
            validate_dirs(root / ".studio")
        if inspect_path(root / PENDING) is not None:
            raise LifecycleError(f"Hay una operación en curso o interrumpida en {root / PENDING}")
        for name in LOCAL:
            validate_dirs(root / name)
        existing = repository_root(root)
        if not existing:
            if args.operation != "init":
                raise LifecycleError("El destino debe ser la raíz de un repositorio Git existente.")
            if any(inspect_path(parent / ".git") is not None for parent in root.parents):
                raise LifecycleError("El destino está dentro de otro repositorio Git.")
            if root.is_dir() and git(root, "rev-parse", "--is-bare-repository", check=False).stdout == b"true\n":
                raise LifecycleError("El destino es un repositorio Git sin árbol de trabajo.")
        marker = read_file(root / MANIFEST)
        if args.operation == "update" and marker is None:
            raise LifecycleError(f"Falta {MANIFEST}. Ejecuta primero init o install.")
        if marker is not None and not existing:
            raise LifecycleError(f"Se encontró {MANIFEST} sin repositorio Git. Revisa la instalación previa.")
        tracked = set()
        if existing:
            tracked = {os.fsdecode(name) for name in git(root, "ls-files", "-z").stdout.split(b"\0") if name}
        if any(
            name.casefold() == local or name.casefold().startswith(local + "/")
            for name in tracked for local in LOCAL
        ):
            raise LifecycleError("El índice de Git ya contiene archivos de .studio/local o .studio/state.")
        tools = args.engine_tools
        repair = marker is not None and args.operation != "update"
        if repair:
            installed_version, _ = read_manifest(marker)
            if not local_state_ignored(root):
                raise LifecycleError("Git debe ignorar .studio/local/ y .studio/state/. Revisa las exclusiones.")
            if root == SOURCE or tools is None:
                version, files = installed_version, None
            else:
                version, files = distribution()
            if version != installed_version:
                raise LifecycleError("This game uses a different studio version. Run update from the template.")
            changes, messages = [], [f"Studio {version} is already installed."]
        else:
            version, files = distribution()
        engine = detect_engine(root, tracked)
        if not repair:
            changes, messages = plan_files(root, version, files, marker, engine, tracked)
        if tools is not None:
            additions = tools.plan(root, files)
            # The manifest is the final write and triggers Git initialization.
            index = len(changes) - 1 if changes and changes[-1].name == MANIFEST else len(changes)
            changes[index:index] = additions
        print(f"{'Aplicar' if args.apply else 'Vista previa'} {args.operation} {version} en {root}")
        print(f"Motor detectado: {engine}")
        if not existing:
            print("Inicializar repositorio Git")
        for message in messages:
            print(message)
        print_changes(changes)
        if not changes:
            print("Sin cambios")
        if args.apply and changes:
            apply_plan(root, changes, not existing)
        elif not changes and not local_state_ignored(root):
            raise LifecycleError("Git debe ignorar .studio/local/ y .studio/state/. Revisa las exclusiones.")
        if tools is not None:
            tools.runtime(root, args, apply=args.apply)
        return 0
    except (OSError, ValueError, RuntimeError, LifecycleError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


def register(subparsers, *, engine_tools=None) -> None:
    """Registra los subcomandos del ciclo de vida en la CLI principal."""
    for operation, description in (
        ("init", "Inicializa un juego nuevo o un clon de la plantilla"),
        ("install", "Instala el estudio en un repositorio Git existente"),
        ("update", "Actualiza los archivos gestionados del estudio"),
    ):
        parser = subparsers.add_parser(operation, help=description, description=description)
        if operation == "init":
            parser.add_argument("target", metavar="DESTINO", nargs="?", help="Raíz del juego (actual por defecto)")
        else:
            parser.add_argument("target", metavar="DESTINO", help="Raíz del repositorio del juego")
        parser.add_argument("--apply", action="store_true", help="Escribe los cambios de la vista previa")
        if engine_tools is not None:
            engine_tools.options(parser)
        parser.set_defaults(handler=run, operation=operation, engine_tools=engine_tools)
