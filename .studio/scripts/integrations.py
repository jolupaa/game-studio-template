"""Inventario local y planificación de comandos de herramientas de producción."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass
import gzip
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


@dataclass(frozen=True)
class Adapter:
    executables: tuple[str, ...]
    version_flag: str | None
    actions: tuple[str, ...]
    plan: Callable | None = None


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def read_object(path: Path) -> dict:
    try:
        value = json.loads(read_text(path))
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def blend_version(path: Path) -> str | None:
    try:
        with path.open("rb") as stream:
            header = stream.read(12)
        if header.startswith(b"\x1f\x8b"):
            with gzip.open(path, "rb") as stream:
                header = stream.read(12)
    except (OSError, EOFError):
        return None
    if header.startswith(b"BLENDER") and len(header) == 12 and header[9:].isdigit():
        return f"{int(header[9:10])}.{int(header[10:12])}"
    return None


def find_projects(adapter: str, project: Path) -> list[dict]:
    patterns = {
        "unity": "ProjectSettings/ProjectVersion.txt",
        "unreal": "*.uproject",
        "godot": "project.godot",
        "blender": "*.blend",
        "cmake": "CMakeLists.txt",
        "ctest": "CMakeLists.txt",
        "mcp": ".mcp.json",
    }
    pattern = patterns.get(adapter)
    if pattern is None:
        return []
    candidates = sorted(project.glob(pattern)) if project.is_dir() else [project]
    matches = []
    for path in candidates:
        if not path.is_file() or not path.match(pattern):
            continue
        match = {"path": str(path), "version": None}
        if adapter == "unity":
            version = re.search(r"^m_EditorVersion:\s*(\S+)", read_text(path), re.M)
            match["version"] = version[1] if version else None
        elif adapter == "unreal":
            association = read_object(path).get("EngineAssociation")
            if isinstance(association, str) and association:
                match["association"] = association
                if re.fullmatch(r"\d+\.\d+(?:\.\d+)?", association):
                    match["version"] = association
        elif adapter == "godot":
            version = re.search(r'^config/features\s*=\s*PackedStringArray\(\s*"(\d+\.\d+)', read_text(path), re.M)
            match["version"] = version[1] if version else None
        elif adapter == "blender":
            match["version"] = blend_version(path)
        elif adapter == "mcp":
            servers = read_object(path).get("mcpServers", {})
            match["servers"] = sorted(servers) if isinstance(servers, dict) else []
        matches.append(match)
    return matches


def unity_installations() -> list[tuple[str, Path]]:
    if os.name == "nt":
        folder = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Unity/Hub/Editor"
        relative = "Editor/Unity.exe"
    elif sys.platform == "darwin":
        folder, relative = Path("/Applications/Unity/Hub/Editor"), "Unity.app"
    else:
        folder, relative = Path.home() / "Unity/Hub/Editor", "Editor/Unity"
    versions = sorted(folder.glob("*"), key=lambda path: tuple(map(int, re.findall(r"\d+", path.name))), reverse=True)
    return [(version.name, version / relative) for version in versions if version.is_dir()]


def app_binary(path: Path) -> Path:
    if path.suffix == ".app":
        binaries = {"Blender": "Blender", "Godot": "Godot", "Unity": "Unity", "UnrealEditor": "UnrealEditor"}
        return path / "Contents/MacOS" / binaries.get(path.stem, path.stem)
    return path


def unreal_editor_paths(engine: Path) -> tuple[Path, ...]:
    binaries = engine / "Engine/Binaries"
    return (
        binaries / "Linux/UnrealEditor", binaries / "Win64/UnrealEditor.exe",
        binaries / "Mac/UnrealEditor.app",
    )


def resolve_executable(adapter_id: str, override: str | None, projects: list[dict]) -> Path | None:
    adapter = ADAPTERS[adapter_id]
    if not adapter.executables:
        return None
    configured = override or os.environ.get(f"STUDIO_{adapter_id.upper()}_EXECUTABLE")
    if configured:
        found = shutil.which(str(app_binary(Path(configured).expanduser())))
        return Path(found).absolute() if found else None
    candidates: list[Path | str] = []
    preferred_version = projects[0]["version"] if len(projects) == 1 else None
    if adapter_id == "unity":
        installations = unity_installations()
        candidates.extend(path for version, path in installations if version == preferred_version)
        # A detected project pins the Hub editor version when no explicit editor was selected.
        if not preferred_version:
            candidates.extend(path for _, path in installations)
        candidates.extend(adapter.executables)
    elif adapter_id == "unreal" and os.environ.get("STUDIO_UNREAL_ROOT"):
        candidates.extend(unreal_editor_paths(Path(os.environ["STUDIO_UNREAL_ROOT"]).expanduser()))
    candidates.extend(adapter.executables if adapter_id != "unity" else ())
    if adapter_id in {"godot", "blender"}:
        candidates.append(Path("/Applications") / f"{adapter_id.title()}.app")
    for candidate in candidates:
        found = shutil.which(str(app_binary(Path(candidate))))
        if found:
            return Path(found).absolute()
    return None


def unreal_root(executable: Path | None) -> Path | None:
    configured = os.environ.get("STUDIO_UNREAL_ROOT")
    if configured:
        return Path(configured).expanduser().resolve()
    if executable:
        for parent in executable.resolve().parents:
            if parent.name == "Engine" and (parent / "Build").is_dir():
                return parent.parent
    return None


def executable_version(adapter_id: str, executable: Path, probe: bool) -> tuple[str | None, str | None]:
    if adapter_id == "unreal":
        root = unreal_root(executable)
        build = read_object(root / "Engine/Build/Build.version") if root else {}
        parts = [build.get(key) for key in ("MajorVersion", "MinorVersion", "PatchVersion")]
        if all(type(part) is int for part in parts):
            return ".".join(map(str, parts)), None
    version_flag = ADAPTERS[adapter_id].version_flag
    if not probe or version_flag is None:
        if adapter_id == "unity":
            for version, path in unity_installations():
                if app_binary(path) == executable:
                    return version, None
        return None, None
    if executable.suffix.lower() in {".bat", ".cmd"}:
        return None, "La consulta de versión requiere un ejecutable directo."
    try:
        result = subprocess.run(
            [str(executable), version_flag], shell=False, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, errors="replace", timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, str(exc)
    if result.returncode:
        return None, f"La consulta de versión devolvió {result.returncode}."
    lines = (result.stdout or result.stderr).strip().splitlines()
    return (lines[0], None) if lines else (None, "La consulta no devolvió una versión.")


def base_dir(path: Path) -> Path:
    return path if path.is_dir() else path.parent


def log_locations(adapter: str, project: Path) -> list[str]:
    home = Path.home()
    if adapter == "unity":
        if os.name == "nt":
            location = Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local")) / "Unity/Editor"
        elif sys.platform == "darwin":
            location = home / "Library/Logs/Unity"
        else:
            location = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")) / "unity3d"
        return [str(location / "Editor.log")]
    if adapter == "unreal":
        return [str(base_dir(project) / "Saved/Logs")]
    return []


def required(args: argparse.Namespace, key: str) -> str:
    value = getattr(args, key)
    if not value:
        raise ValueError(f"indica --{key.replace('_', '-')}.")
    return value


def unreal_token(value: str, key: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+", value):
        raise ValueError(f"usa letras, cifras o guiones bajos en --{key}.")
    return value


def path_arg(args: argparse.Namespace, key: str, cwd: Path, *, existing: bool = False) -> str:
    path = (cwd / Path(required(args, key)).expanduser()).resolve()
    if existing and not path.is_file():
        raise ValueError(f"no existe el archivo de --{key}: {path}")
    return str(path)


def with_log(flag: str, args: argparse.Namespace, cwd: Path) -> list[str]:
    if not args.log:
        return []
    return [flag, path_arg(args, "log", cwd)]


def plan_unity(action: str, args: argparse.Namespace, cwd: Path, marker: Path, exe: Path) -> list[str]:
    command = ["-projectPath", str(cwd), "-logFile", path_arg(args, "log", cwd) if args.log else "-"]
    if action == "open":
        return ["-projectPath", str(cwd), *with_log("-logFile", args, cwd)]
    command += ["-batchmode", "-nographics"]
    if action == "test":
        platform = args.platform or "EditMode"
        if platform not in {"EditMode", "PlayMode"}:
            raise ValueError("usa --platform EditMode o PlayMode para las pruebas de Unity.")
        return command + ["-runTests", "-testPlatform", platform, "-testResults", path_arg(args, "output", cwd)]
    command.append("-quit")
    if action == "build":
        flags = {"linux64": "-buildLinux64Player", "win64": "-buildWindows64Player", "macos": "-buildOSXUniversalPlayer"}
        platform = required(args, "platform")
        if platform not in flags:
            raise ValueError("usa --platform linux64, win64 o macos para el build de Unity.")
        command += [flags[platform], path_arg(args, "output", cwd)]
    if action == "import" and args.input:
        package = path_arg(args, "input", cwd, existing=True)
        if Path(package).suffix.lower() != ".unitypackage":
            raise ValueError("usa un archivo .unitypackage en --input.")
        command += ["-importPackage", package]
    return command


def unreal_script(exe: Path, name: str) -> Path:
    root = unreal_root(exe)
    if root is None:
        raise ValueError("no se encontró la raíz de Unreal. Configura STUDIO_UNREAL_ROOT.")
    batch = root / "Engine/Build/BatchFiles"
    suffix = ".bat" if os.name == "nt" else ".sh"
    if name == "Build" and os.name != "nt":
        batch /= "Mac" if sys.platform == "darwin" else "Linux"
    script = batch / f"{name}{suffix}"
    if not script.is_file():
        raise ValueError(f"no se encontró {script}.")
    return script


def plan_unreal(action: str, args: argparse.Namespace, cwd: Path, marker: Path, exe: Path) -> list[str]:
    project = str(marker)
    log = [f"-abslog={path_arg(args, 'log', cwd)}"] if args.log else []
    if action == "compile":
        target = unreal_token(required(args, "target"), "target")
        platform = unreal_token(required(args, "platform"), "platform")
        configuration = unreal_token(args.configuration or "Development", "configuration")
        build_log = [f"-Log={path_arg(args, 'log', cwd)}"] if args.log else []
        return [
            str(unreal_script(exe, "Build")), f"-Target={target} {platform} {configuration}",
            f"-Project={project}", *build_log,
        ]
    if action == "build":
        if args.log:
            raise ValueError("RunUAT gestiona su log. Consulta la ruta indicada al final de su salida.")
        platform = unreal_token(required(args, "platform"), "platform")
        configuration = unreal_token(args.configuration or "Development", "configuration")
        return [
            str(unreal_script(exe, "RunUAT")), "BuildCookRun", f"-project={project}",
            f"-platform={platform}", f"-clientconfig={configuration}",
            "-build", "-cook", "-stage", "-pak", "-archive",
            f"-archivedirectory={path_arg(args, 'output', cwd)}", "-unattended",
        ]
    command = [project, *log]
    if action == "test":
        test = required(args, "filter")
        if not re.fullmatch(r"[\w.]+", test):
            raise ValueError("usa un nombre o prefijo de prueba con letras, números, puntos y guiones bajos.")
        report = [f"-ReportExportPath={path_arg(args, 'output', cwd)}"] if args.output else []
        return command + ["-unattended", "-NullRHI", "-stdout", f"-ExecCmds=Automation RunTest {test};Quit", *report]
    if action == "import":
        return command + ["-unattended", "-run=pythonscript", f"-script={path_arg(args, 'script', cwd, existing=True)}"]
    return command


def plan_godot(action: str, args: argparse.Namespace, cwd: Path, marker: Path, exe: Path) -> list[str]:
    command = ["--path", str(cwd), *with_log("--log-file", args, cwd)]
    if action == "open":
        return command + ["--editor"]
    command.insert(0, "--headless")
    if action == "import":
        return command + ["--import"]
    if action == "build":
        preset = required(args, "preset")
        presets = cwd / "export_presets.cfg"
        if not presets.is_file():
            raise ValueError("falta export_presets.cfg.")
        names = re.findall(r'^\s*name\s*=\s*("(?:\\.|[^"\\])*")[ \t]*$', read_text(presets), re.M)
        if json.dumps(preset, ensure_ascii=False) not in names and json.dumps(preset) not in names:
            raise ValueError(f"no se encontró el preset {preset!r} en export_presets.cfg.")
        return command + ["--export-release", preset, path_arg(args, "output", cwd)]
    command += ["--script", path_arg(args, "script", cwd, existing=True)]
    return command + (["--check-only"] if action == "compile" else [])


def plan_blender(action: str, args: argparse.Namespace, cwd: Path, marker: Path | None, exe: Path) -> list[str]:
    command = ["--disable-autoexec"]
    if action == "import":
        source = path_arg(args, "input", cwd, existing=True)
        output = path_arg(args, "output", cwd)
        if Path(source).suffix.lower() not in {".gltf", ".glb"} or Path(output).suffix.lower() != ".blend":
            raise ValueError("usa .gltf/.glb como entrada y .blend como salida de importación.")
        script = Path(__file__).resolve().parents[1] / "integrations/blender/import_gltf.py"
        return ["--background", "--factory-startup", *command, "--python-exit-code", "1",
                "--python", str(script), "--", source, output]
    command.append(str(marker))
    if action == "open":
        return command
    command.insert(0, "--background")
    if action == "test":
        return command + ["--python-exit-code", "1", "--python", path_arg(args, "script", cwd, existing=True)]
    frame = args.frame if args.frame is not None else 1
    return command + ["--render-output", path_arg(args, "output", cwd), "--render-frame", str(frame)]


def plan_tools(action: str, args: argparse.Namespace, cwd: Path, marker: Path | None, exe: Path) -> list[str]:
    adapter = args.adapter
    if adapter == "sd-cli":
        model = path_arg(args, "input", cwd, existing=True)
        target = path_arg(args, "output", cwd)
        if Path(target).exists() or Path(target).suffix.lower() != ".png":
            raise ValueError("Choose a new PNG output path.")
        return ["-m", model, "-p", required(args, "prompt"), "-o", target]
    if adapter == "cmake":
        build = path_arg(args, "output", cwd)
        if action == "configure":
            return ["-S", str(cwd), "-B", build]
        return ["--build", build] if action == "build" else ["--open", build]
    if adapter == "ctest":
        return ["--test-dir", path_arg(args, "output", cwd), "--output-on-failure", *with_log("-O", args, cwd)]
    source = path_arg(args, "input", cwd, existing=True)
    if adapter == "ffprobe":
        return ["-v", "error", "-show_format", "-show_streams", "-of", "json", source]
    if adapter == "magick" and action == "inspect":
        return ["identify", source]
    if adapter == "ffmpeg":
        return ["-nostdin", "-n", "-i", source, path_arg(args, "output", cwd)]
    return [source, path_arg(args, "output", cwd)]


ADAPTERS = {
    "unity": Adapter(("Unity", "Unity.exe"), "-version", ("open", "compile", "test", "build", "import"), plan_unity),
    "unreal": Adapter(("UnrealEditor", "UnrealEditor.exe"), None, ("open", "compile", "test", "build", "import"), plan_unreal),
    "godot": Adapter(("godot", "godot4", "godot-mono"), "--version", ("open", "compile", "test", "build", "import"), plan_godot),
    "blender": Adapter(("blender",), "--version", ("open", "test", "render", "import"), plan_blender),
    "ffprobe": Adapter(("ffprobe",), "-version", ("inspect",), plan_tools),
    "ffmpeg": Adapter(("ffmpeg",), "-version", ("convert",), plan_tools),
    "magick": Adapter(("magick",), "-version", ("inspect", "convert"), plan_tools),
    "sd-cli": Adapter(("sd-cli",), None, ("generate",), plan_tools),
    "cmake": Adapter(("cmake",), "--version", ("configure", "build", "open"), plan_tools),
    "ctest": Adapter(("ctest",), "--version", ("test",), plan_tools),
    "mcp": Adapter((), None, ()),
}


def detect(args: argparse.Namespace) -> int:
    project = args.project.expanduser().resolve()
    if not project.exists():
        raise ValueError(f"no existe la ruta del proyecto: {project}")
    if args.executable and not args.adapter:
        raise ValueError("--executable requiere seleccionar un adaptador.")
    rows = []
    for name in (args.adapter,) if args.adapter else ADAPTERS:
        projects = find_projects(name, project)
        executable = resolve_executable(name, args.executable, projects)
        version, error = executable_version(name, executable, args.probe) if executable else (None, None)
        row = {
            "id": name, "available": bool(projects) if name == "mcp" else executable is not None,
            "executable": str(executable) if executable else None, "version": version,
            "projects": projects, "actions": ADAPTERS[name].actions, "log_paths": log_locations(name, project),
        }
        if error:
            row["probe_error"] = error
        rows.append(row)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for row in rows:
            status = row["executable"] or ("configuración encontrada" if row["available"] else "sin detectar")
            version = f" ({row['version']})" if row["version"] else ""
            print(f"{row['id']}: {status}{version}")
            for item in row["projects"]:
                details = item.get("version") or item.get("association") or ", ".join(item.get("servers", []))
                print(f"  {item['path']}" + (f" ({details})" if details else ""))
            for path in row["log_paths"]:
                print(f"  Logs: {path}")
            if row.get("probe_error"):
                print(f"  {row['probe_error']}")
    return 0


def command(args: argparse.Namespace) -> int:
    project = args.project.expanduser().resolve()
    if not project.exists():
        raise ValueError(f"no existe la ruta del proyecto: {project}")
    adapter = ADAPTERS[args.adapter]
    if args.action not in adapter.actions or adapter.plan is None:
        raise ValueError(f"{args.adapter} admite: {', '.join(adapter.actions) or 'solo detección'}.")
    projects = find_projects(args.adapter, project)
    executable = resolve_executable(args.adapter, args.executable, projects)
    if executable is None:
        raise ValueError(f"no se encontró el ejecutable de {args.adapter}. Usa --executable.")
    needs_marker = args.adapter in {"unity", "unreal", "godot"} or (
        args.adapter == "blender" and args.action != "import"
    ) or (args.adapter == "cmake" and args.action == "configure")
    marker = None
    cwd = base_dir(project)
    if needs_marker:
        if not projects:
            raise ValueError(f"no se encontró un proyecto de {args.adapter} en {project}.")
        if len(projects) > 1:
            raise ValueError("se encontraron varios proyectos. Selecciona un archivo con --project.")
        marker = Path(projects[0]["path"])
        cwd = marker.parent.parent if args.adapter == "unity" else marker.parent
    if args.log and args.adapter not in {"unity", "unreal", "godot", "ctest"}:
        raise ValueError(f"{args.adapter} no admite --log. Captura su salida y errores desde el proceso.")
    argv = adapter.plan(args.action, args, cwd, marker, executable)
    if args.adapter != "unreal" or args.action not in {"compile", "build"}:
        if args.adapter == "unreal" and args.action in {"import", "test"}:
            commandlet = executable.with_name("UnrealEditor-Cmd.exe")
            if executable.name.lower() == "unrealeditor.exe" and commandlet.is_file():
                executable = commandlet
        argv.insert(0, str(executable))
    result = {"cwd": str(cwd), "argv": argv}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Directorio de trabajo: {cwd}")
        print(f"Argumentos (JSON): {json.dumps(argv, ensure_ascii=False)}")
    return 0


def handle(args: argparse.Namespace) -> int:
    try:
        return args.integration_handler(args)
    except (OSError, ValueError) as exc:
        print(f"Error de integración: {exc}", file=sys.stderr)
        return 2


def register(subparsers) -> None:
    parser = subparsers.add_parser("integrations", help="Detectar herramientas y preparar comandos")
    commands = parser.add_subparsers(dest="integration_action", required=True)
    inventory = commands.add_parser("detect", help="Inventariar editores, utilidades y proyectos locales")
    inventory.add_argument("adapter", nargs="?", choices=ADAPTERS)
    inventory.add_argument("--probe", action="store_true", help="Consultar la versión de ejecutables encontrados")
    inventory.set_defaults(handler=handle, integration_handler=detect)
    preview = commands.add_parser("command", help="Preparar argv y cwd sin ejecutar la operación")
    preview.add_argument("adapter", choices=ADAPTERS)
    preview.add_argument("action", help="Operación disponible para este adaptador")
    for key, description in {
        "platform": "Plataforma de build o modo de prueba de Unity",
        "configuration": "Configuración de Unreal",
        "target": "Nombre del target de Unreal",
        "preset": "Nombre del preset de exportación de Godot",
        "filter": "Nombre o prefijo de prueba de Unreal",
        "input": "Archivo de entrada",
        "output": "Ruta del artefacto, informe o directorio de build",
        "script": "Script de importación o prueba del proyecto",
        "prompt": "Text prompt for a local image model",
        "log": "Ruta de log para los adaptadores que la admiten",
    }.items():
        preview.add_argument(f"--{key}", help=description)
    preview.add_argument("--frame", type=int, help="Fotograma para render de Blender")
    preview.set_defaults(handler=handle, integration_handler=command)
    for child in (inventory, preview):
        child.add_argument("--project", type=Path, default=Path.cwd(), help="Directorio o archivo del proyecto")
        child.add_argument("--executable", help="Ruta explícita o nombre del ejecutable en PATH")
        child.add_argument("--json", action="store_true", help="Emitir JSON")
