"""Preparación de los runtimes y puentes de editor que usan los clientes MCP de motor.

`plan_packages` y `preview_packages` solo leen. `install_packages` descarga las
dependencias externas cuando se pide de forma explícita. Los cambios de los
manifiestos del proyecto los escribe quien aplique el plan.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

BLENDER_VERSION = "2.3.3"
BLENDER_SPEC = f"mcp-for-blender@{BLENDER_VERSION}"
BLENDER_REQUIREMENT = f"mcp-for-blender=={BLENDER_VERSION}"
BLENDER_ADDON_SHA256 = "8f94e20bce81ca83a0b422d931cc4271cc0740f60eeac6bc812ed2b85ce9dda4"
GODOT_NAME = "@coding-solo/godot-mcp"
GODOT_VERSION = "0.1.1"
GODOT_SPEC = f"{GODOT_NAME}@{GODOT_VERSION}"
GODOT_INTEGRITY = "sha512-tSwmKN5D3JWGfnyPFxijxjdsT+GKIQrf9g6zYNefLvOVYx2UTC9PhyFFHc9vphtjyFrtjYf1n5Vq1zRNN3UXBA=="
UNITY_PACKAGE = "com.coplaydev.unity-mcp"
UNITY_COMMIT = "c14de1e6dc01ab42d2bb358730cff954bce0ce6b"  # etiqueta v10.1.0
UNITY_PACKAGE_URL = f"https://github.com/CoplayDev/unity-mcp.git?path=/MCPForUnity#{UNITY_COMMIT}"
UNITY_SERVER_REQUIREMENT = "mcpforunityserver==10.1.0"
UNITY_MINIMUM = (2021, 3)
UNITY_MANIFEST = "Packages/manifest.json"
UNREAL_PLUGINS = ("ModelContextProtocol", "AllToolsets")

STAGED_ADDON = ".studio/state/engine-runtime/blender/blender_mcp.py"
ADDON_NAME_RE = re.compile(r"""["']name["']\s*:\s*["'](?:MCP for Blender|Blender MCP)["']""")
TIMEOUT = 600

PRINT_ADDON_PATH = "from blender_mcp.addon_manager import get_bundled_addon_path as p; print(p())"
BLENDER_COMMANDS = (
    ("uvx", BLENDER_SPEC, "--help"),
    ("uvx", "--from", BLENDER_REQUIREMENT, "python", "-I", "-c", PRINT_ADDON_PATH),
)
GODOT_COMMANDS = (("npm", "exec", "--yes", "--ignore-scripts", f"--package={GODOT_SPEC}", "--", "node", "-e",
                   "console.log(process.env.npm_config_cache)"),)
UNITY_COMMANDS = (("uvx", "--from", UNITY_SERVER_REQUIREMENT, "mcp-for-unity", "--help"),)

NEXT_STEPS = {
    "blender-addon": "En Blender: Preferences > Add-ons, activa 'MCP for Blender' y conecta el servidor desde "
                     "la barra lateral (View3D). Reinicia Blender si ya estaba abierto.",
    "godot-runtime": "No hay puente de editor. Define GODOT_PATH si el ejecutable de Godot no se detecta.",
    "unity-bridge": "Abre el proyecto en Unity, espera a que resuelva el paquete (requiere Git y uv) e inicia "
                    "el servidor HTTP en 127.0.0.1:8080 desde Window > MCP for Unity.",
    "unreal-bridge": "Reinicia Unreal Editor y arranca el servidor en 127.0.0.1:8000/mcp con la consola "
                     "(ModelContextProtocol.StartServer) o con -ModelContextProtocolStartServer.",
}
UNREAL_MANUAL = ("No se ha verificado un motor con los plugins ModelContextProtocol y AllToolsets para este "
                 "proyecto. Define UE_ENGINE_ROOT con la instalación que usa, o activa los plugins en el editor.")


class ProvisionError(RuntimeError):
    """Algún paso de la instalación ha fallado; `report` conserva el resultado completo."""

    def __init__(self, message: str, report: dict):
        super().__init__(message)
        self.report = report


# --- lectura del proyecto ---------------------------------------------------

def _project_file(root: Path, relative: str) -> Path:
    path = root / relative
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"{relative} apunta fuera del proyecto.")
    return path


def _read_json(root: Path, relative: str) -> tuple[dict, bytes]:
    raw = _project_file(root, relative).read_bytes()
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except ValueError as error:
        raise ValueError(f"{relative} no es JSON válido: {error}") from error
    if not isinstance(data, dict):
        raise ValueError(f"{relative} debe contener un objeto JSON.")
    return data, raw


def _dump_like(data: dict, original: bytes, default_indent: str) -> bytes:
    """Serializa respetando sangría, fin de línea, BOM y salto final del original."""
    text = original.decode("utf-8-sig")
    indent = re.search(r'\n([ \t]+)"', text)
    result = json.dumps(data, ensure_ascii=False, indent=indent[1] if indent else default_indent)
    if text.endswith("\n"):
        result += "\n"
    if "\r\n" in text:
        result = result.replace("\n", "\r\n")
    bom = b"\xef\xbb\xbf" if original.startswith(b"\xef\xbb\xbf") else b""
    return bom + result.encode("utf-8")


def _unity_version(root: Path) -> tuple[int, int] | None:
    try:
        text = (root / "ProjectSettings/ProjectVersion.txt").read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    match = re.search(r"^m_EditorVersion:\s*(\d+)\.(\d+)", text, re.MULTILINE)
    return (int(match[1]), int(match[2])) if match else None


def _unity_project(root: Path) -> bool:
    return (root / "ProjectSettings/ProjectVersion.txt").is_file() and (root / UNITY_MANIFEST).is_file()


def _unity_change(root: Path) -> tuple[str, bytes | None]:
    """Estado del puente (pendiente, presente o manual) y nuevo manifiesto si procede."""
    version = _unity_version(root)
    if version is None or version < UNITY_MINIMUM:
        return "manual", None
    data, raw = _read_json(root, UNITY_MANIFEST)
    dependencies = data.get("dependencies")
    if not isinstance(dependencies, dict):
        raise ValueError(f"{UNITY_MANIFEST} necesita un objeto 'dependencies'.")
    if UNITY_PACKAGE in dependencies:
        return "present", None
    dependencies[UNITY_PACKAGE] = UNITY_PACKAGE_URL
    return "pending", _dump_like(data, raw, "  ")


def _engine_candidates(root: Path, association: str) -> list[Path]:
    if os.environ.get("UE_ENGINE_ROOT"):
        return [Path(os.environ["UE_ENGINE_ROOT"])]
    candidates = [root, root.parent]  # compilación desde código fuente
    if sys.platform == "win32":
        programs = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        candidates.append(programs / "Epic Games" / f"UE_{association}")
    else:
        settings = Path.home() / ("Library/Application Support/Epic" if sys.platform == "darwin" else ".config/Epic")
        try:
            registry = (settings / "UnrealEngine/Install.ini").read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            registry = ""
        keys = {association, f"UE_{association}"}
        for line in registry.splitlines():
            key, separator, value = line.partition("=")
            if separator and key.strip() in keys:
                candidates.append(Path(value.strip()))
        if sys.platform == "darwin":
            candidates.append(Path("/Users/Shared/Epic Games") / f"UE_{association}")
    return candidates


def _has_unreal_plugins(root: Path, association: str) -> bool:
    if not association:
        return False
    for candidate in _engine_candidates(root, association):
        engine = candidate if candidate.name == "Engine" else candidate / "Engine"
        plugins = engine / "Plugins"
        if not plugins.is_dir():
            continue
        if re.fullmatch(r"\d+\.\d+", association):
            try:
                build = json.loads((engine / "Build/Build.version").read_text(encoding="utf-8-sig"))
                if f"{build['MajorVersion']}.{build['MinorVersion']}" != association:
                    continue
            except (OSError, ValueError, KeyError, TypeError):
                pass  # sin metadatos, deciden los descriptores
        if all(next(plugins.rglob(f"{name}.uplugin"), None) for name in UNREAL_PLUGINS):
            return True
    return False


def _unreal_change(root: Path, projects: list[Path]) -> tuple[str, str | None, bytes | None]:
    if len(projects) != 1:
        return "manual", None, None
    relative = projects[0].name
    data, raw = _read_json(root, relative)
    plugins = data.get("Plugins", [])
    if not isinstance(plugins, list) or not all(isinstance(item, dict) for item in plugins):
        raise ValueError(f"{relative} tiene una lista 'Plugins' no válida.")
    if not _has_unreal_plugins(root, str(data.get("EngineAssociation", ""))):
        return "manual", None, None
    changed = False
    for name in UNREAL_PLUGINS:
        entries = [item for item in plugins if item.get("Name") == name]
        if not entries:
            plugins.append({"Name": name, "Enabled": True, "TargetAllowList": ["Editor"]})
            changed = True
        for item in entries:
            if item.get("Enabled") is not True:
                item["Enabled"] = True
                changed = True
    if not changed:
        return "present", None, None
    data["Plugins"] = plugins
    return "pending", relative, _dump_like(data, raw, "\t")


def _inspect(root: Path) -> tuple[dict[str, bytes], dict[str, str]]:
    changes: dict[str, bytes] = {}
    bridges: dict[str, str] = {}
    if _unity_project(root):
        bridges["unity-bridge"], content = _unity_change(root)
        if content is not None:
            changes[UNITY_MANIFEST] = content
    projects = sorted(path for path in root.glob("*.uproject") if path.is_file())
    if projects:
        bridges["unreal-bridge"], relative, content = _unreal_change(root, projects)
        if content is not None:
            changes[relative] = content
    return changes, bridges


def plan_packages(root: Path) -> dict[str, bytes]:
    """Contenido completo de los manifiestos que deben cambiar, por ruta relativa."""
    return _inspect(Path(root))[0]


def _runtime_steps(root: Path) -> list[tuple[str, tuple]]:
    steps = [("blender-runtime", BLENDER_COMMANDS), ("godot-runtime", GODOT_COMMANDS)]
    if _unity_project(root):
        steps.append(("unity-runtime", UNITY_COMMANDS))
    return steps


def _bridge_item(name: str, status: str) -> dict:
    if status == "manual":
        if name == "unreal-bridge":
            return _item(name, "manual", UNREAL_MANUAL)
        return _item(name, "manual", "El puente requiere Unity 2021.3 o posterior.")
    if status == "pending":
        return _item(name, "pending-project-change", "Falta aplicar el cambio del manifiesto.", NEXT_STEPS[name])
    return _item(name, "needs-editor", "El proyecto declara el puente; no se ha comprobado el editor.",
                 NEXT_STEPS[name])


def _item(name: str, status: str, detail: str = "", next_step: str = "") -> dict:
    return {"id": name, "status": status, "detail": detail, "next_step": next_step}


def preview_packages(root: Path) -> dict:
    """Plan legible y sin efectos: no ejecuta procesos, no descarga y no escribe."""
    root = Path(root)
    changes, bridges = _inspect(root)
    return {
        "project_changes": sorted(changes),
        "runtime": [{"id": name, "commands": [list(argv) for argv in commands]}
                    for name, commands in _runtime_steps(root)],
        "staged_files": [STAGED_ADDON],
        "bridges": [_bridge_item(name, status) for name, status in bridges.items()],
    }


# --- instalación -------------------------------------------------------------

def _execute(run: Callable, argv: tuple, workdir: str) -> str:
    executable = shutil.which(argv[0])
    if not executable:
        raise RuntimeError(f"no se encuentra '{argv[0]}' en PATH; instálalo (uv o Node.js 18+) y repite.")
    result = run([executable, *argv[1:]], cwd=workdir, env={**os.environ, "DISABLE_TELEMETRY": "true"},
                 stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TIMEOUT)
    if result.returncode:
        tail = "\n".join((result.stderr or result.stdout or "").strip().splitlines()[-8:])
        raise RuntimeError(f"'{' '.join(argv[:3])} ...' terminó con código {result.returncode}: {tail}")
    return result.stdout


def _write(path: Path, content: bytes) -> None:
    """Sustitución atómica; conserva los permisos del archivo anterior."""
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".engine-")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(content)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _install_blender(root: Path, run: Callable, workdir: str) -> bytes:
    _execute(run, BLENDER_COMMANDS[0], workdir)
    lines = _execute(run, BLENDER_COMMANDS[1], workdir).strip().splitlines()
    if not lines:
        raise RuntimeError("el paquete no ha indicado dónde está su add-on.")
    content = Path(lines[-1]).read_bytes()
    if hashlib.sha256(content).hexdigest() != BLENDER_ADDON_SHA256:
        raise RuntimeError(f"el SHA-256 del add-on de {BLENDER_SPEC} no coincide con el fijado.")
    staged = _project_file(root, STAGED_ADDON)
    if not staged.is_file() or staged.read_bytes() != content:
        _write(staged, content)
    return content


def _install_godot(run: Callable, workdir: str) -> None:
    lines = _execute(run, GODOT_COMMANDS[0], workdir).strip().splitlines()
    if not lines or not Path(lines[-1]).is_absolute():
        raise RuntimeError("npm no ha indicado su directorio de caché.")
    cache = Path(lines[-1])
    found = set()
    for lock in cache.glob("_npx/*/package-lock.json"):
        try:
            entry = json.loads(lock.read_text(encoding="utf-8"))["packages"][f"node_modules/{GODOT_NAME}"]
            if entry["version"] == GODOT_VERSION:
                found.add(entry["integrity"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    if found != {GODOT_INTEGRITY}:
        raise RuntimeError(f"la integridad de {GODOT_SPEC} en {cache / '_npx'} no coincide con la fijada.")


def _blender_profile_dirs() -> list[Path]:
    """Carpetas de add-ons del perfil de Blender más reciente, o la indicada por variable."""
    override = os.environ.get("BLENDERMCP_ADDONS_DIR") or os.environ.get("BLENDER_USER_ADDONS")
    if override:
        return [Path(override).expanduser()]
    if sys.platform == "darwin":
        bases = [Path.home() / "Library/Application Support/Blender"]
    elif sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        bases = [Path(appdata) / "Blender Foundation/Blender"] if appdata else []
    else:
        bases = [Path.home() / ".config/blender",
                 Path.home() / ".var/app/org.blender.Blender/config/blender"]
    profiles = []
    for base in bases:
        for child in base.iterdir() if base.is_dir() else ():
            match = re.fullmatch(r"(\d+)\.(\d+)", child.name)
            if match and child.is_dir():
                profiles.append(((int(match[1]), int(match[2])), child))
    if not profiles:
        return []
    newest = max(profiles, key=lambda profile: profile[0])[1]
    return [newest / "scripts/addons", newest / "extensions/user_default"]


def _existing_addons(directories: list[Path]) -> list[Path]:
    found = []
    for directory in directories:
        if not directory.is_dir():
            continue
        for entry in sorted(directory.iterdir()):
            path = entry / "__init__.py" if entry.is_dir() else entry
            if path.suffix == ".py" and path.is_file():
                if entry.name == "blender_mcp.py" or ADDON_NAME_RE.search(path.read_text("utf-8", "ignore")):
                    found.append(path)
    return found


def _user_addon(content: bytes) -> dict:
    directories = _blender_profile_dirs()
    if not directories:
        return _item("blender-addon", "manual", "No hay un perfil de usuario de Blender.",
                     f"Abre Blender una vez y repite, o instala {STAGED_ADDON} desde Preferences > Add-ons.")
    existing = _existing_addons(directories)
    different = [path for path in existing if path.read_bytes() != content]
    if different:
        return _item("blender-addon", "conflict",
                     "Hay un add-on distinto y no se ha modificado: " + ", ".join(map(str, different)),
                     f"Compáralo con {STAGED_ADDON}; si quieres sustituirlo, guarda una copia y retíralo.")
    if existing:
        return _item("blender-addon", "present", "Ya instalado: " + ", ".join(map(str, existing)),
                     NEXT_STEPS["blender-addon"])
    target = directories[0] / "blender_mcp.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(content)
    return _item("blender-addon", "needs-activation", f"Copiado en {target}", NEXT_STEPS["blender-addon"])


def install_packages(root: Path, *, blender_user_addon: bool = False, run: Callable | None = None) -> dict:
    """Prepara las cachés fijadas y el add-on. Repetible; solo escribe lo que falta.

    No modifica manifiestos del proyecto. Con `blender_user_addon` copia además el
    add-on al perfil de usuario de Blender, sin sustituir nunca uno distinto.
    """
    root = Path(root).resolve()
    run = run or subprocess.run
    _, bridges = _inspect(root)
    items, failures, addon = [], [], None

    def attempt(name: str, action: Callable):
        try:
            return action()
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            failures.append(f"{name}: {error}")
            items.append(_item(name, "failed", str(error)))
            return None

    with tempfile.TemporaryDirectory() as workdir:  # evita configuración local del proyecto
        for name, commands in _runtime_steps(root):
            if name == "blender-runtime":
                addon = attempt(name, lambda: _install_blender(root, run, workdir))
                done = addon is not None
            else:
                action = (lambda: _install_godot(run, workdir)) if name == "godot-runtime" else (
                    lambda: _execute(run, commands[0], workdir))
                before = len(failures)
                attempt(name, action)
                done = len(failures) == before
            if done:
                items.append(_item(name, "ready", "En la caché local.", NEXT_STEPS.get(name, "")))

    if addon is not None:
        if blender_user_addon:
            result = attempt("blender-addon", lambda: _user_addon(addon))
            if result:
                items.append(result)
        else:
            items.append(_item("blender-addon", "staged", f"Preparado en {STAGED_ADDON}; Blender no se ha tocado.",
                               "Instálalo desde Preferences > Add-ons o repite con --blender-user-addon."))
    items.extend(_bridge_item(name, status) for name, status in bridges.items())
    report = {"items": items}
    if failures:
        retry = f'python .studio/scripts/engine_packages.py apply --project "{root}"'
        if blender_user_addon:
            retry += " --blender-user-addon"
        raise ProvisionError("Preparación incompleta.\n" + "\n".join(failures)
                             + f"\nCorrige la causa (red, proxy o PATH) y repite: {retry}", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Paquetes y puentes MCP de motor")
    parser.add_argument("action", choices=("plan", "apply"))
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--blender-user-addon", action="store_true",
                        help="Copiar el add-on al perfil de usuario de Blender")
    args = parser.parse_args(argv)
    root = args.project.resolve()
    if not root.is_dir():
        raise ValueError(f"No existe el proyecto: {root}")
    if args.action == "plan":
        result = preview_packages(root)
    else:
        changes = plan_packages(root)
        for relative, content in changes.items():
            _write(_project_file(root, relative), content)
        result = {"project_changes": sorted(changes),
                  **install_packages(root, blender_user_addon=args.blender_user_addon)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"Estudio: {exc}", file=sys.stderr)
        sys.exit(1)
