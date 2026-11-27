"""Planifica la configuración MCP de proyecto para Claude Code y Codex.

plan_mcp(root) solo lee .mcp.json y .codex/config.toml dentro de root y devuelve el
contenido completo de los archivos que habría que crear o actualizar. No escribe,
no consulta la configuración global y sus errores no citan el contenido leído.

En Windows, npx se invoca mediante cmd /c. Los registros existentes se conservan,
también los creados en otra plataforma.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

import lifecycle

if sys.version_info >= (3, 11):
    import tomllib
else:  # Python 3.10: copia fijada, véase vendor/tomli/VENDORED.md
    from vendor import tomli as tomllib


CLAUDE_CONFIG = ".mcp.json"
CODEX_CONFIG = ".codex/config.toml"
BLENDER_PACKAGE = "mcp-for-blender@2.3.3"
GODOT_PACKAGE = "@coding-solo/godot-mcp@0.1.1"
WINDOWS = sys.platform == "win32"


class McpConfigError(lifecycle.LifecycleError):
    pass


@dataclass(frozen=True)
class Server:
    # El nombre difiere por cliente para coincidir con registros locales o globales
    # existentes: cada cliente fusiona ámbitos por nombre exacto.
    claude_name: str
    codex_name: str
    settings: dict
    aliases: frozenset[str]
    packages: tuple[str, ...] = ()
    port: int | None = None


SERVERS = (
    Server(
        "blender", "blender", {"command": "uvx", "args": [BLENDER_PACKAGE]},
        frozenset({"blender", "blendermcp", "mcpforblender"}), packages=("mcp-for-blender", "blender-mcp"),
    ),
    # MCP for Unity (CoplayDev): el editor sirve HTTP local.
    Server(
        "UnityMCP", "unityMCP", {"url": "http://127.0.0.1:8080/mcp"},
        frozenset({"unity", "unitymcp", "mcpforunity"}), packages=("mcpforunityserver", "mcp-for-unity"), port=8080,
    ),
    # Plugin ModelContextProtocol del editor de Unreal, puerto predeterminado.
    Server(
        "unreal-mcp", "unreal-mcp", {"url": "http://127.0.0.1:8000/mcp"},
        frozenset({"unreal", "unrealmcp", "unrealmcpproxy", "unrealengine"}), port=8000,
    ),
    Server(
        "godot", "godot", {"command": "npx", "args": ["-y", GODOT_PACKAGE]},
        frozenset({"godot", "godotmcp"}), packages=("@coding-solo/godot-mcp",),
    ),
)


def registered(server: Server, entries: dict) -> bool:
    """Indica si algún registro, por nombre o destino, ya cubre este motor."""
    for name, entry in entries.items():
        if re.sub(r"[^a-z0-9]", "", name.casefold()) in server.aliases:
            return True
        if not isinstance(entry, dict):
            continue
        args = entry.get("args")
        tokens = [entry.get("command"), *(args if isinstance(args, list) else [])]
        for package in server.packages:
            pattern = re.escape(package) + r"(?:[@=<>~!\[].*)?"
            if any(isinstance(token, str) and re.fullmatch(pattern, token) for token in tokens):
                return True
        url = entry.get("url")
        if server.port is not None and isinstance(url, str):
            try:
                parts = urlsplit(url)
                local = parts.hostname in {"localhost", "127.0.0.1", "::1"} and parts.port == server.port
            except ValueError:
                continue
            if local and parts.path.rstrip("/") == "/mcp":
                return True
    return False


def launch_settings(server: Server) -> dict:
    """Ajusta el lanzador a la plataforma sin rutas absolutas del usuario."""
    settings = server.settings
    # En Windows npx es un script .cmd que no se puede lanzar directamente.
    if WINDOWS and settings.get("command") == "npx":
        return {"command": "cmd", "args": ["/c", "npx", *settings["args"]]}
    return settings


# --- Claude Code ------------------------------------------------------------

def unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("hay claves repetidas")
    return result


def reject_constant(_: str) -> None:
    raise ValueError("hay números que JSON no admite")


def plan_claude(current: bytes | None) -> bytes | None:
    text = "{}" if current is None else current.decode("utf-8-sig")
    try:
        data = json.loads(text, object_pairs_hook=unique_object, parse_constant=reject_constant)
    except json.JSONDecodeError as error:
        raise ValueError(f"JSON inválido en la línea {error.lineno}, columna {error.colno}") from None
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        raise ValueError("la raíz y mcpServers deben ser objetos")
    entries = data.get("mcpServers", {})
    missing = {
        server.claude_name: {"type": "http" if "url" in server.settings else "stdio", **launch_settings(server)}
        for server in SERVERS if not registered(server, entries)
    }
    if not missing:
        return None
    data["mcpServers"] = {**entries, **missing}
    indent = re.search(r'\n([ \t]+)"', text)
    result = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=indent[1] if indent else 2) + "\n"
    if "\r\n" in text:
        result = result.replace("\n", "\r\n")
    return result.encode("utf-8")


# --- Codex ------------------------------------------------------------------

def load_toml(text: str) -> dict:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        # El mensaje original puede citar claves; solo se conserva la posición.
        position = re.search(r"\(at line (\d+), column (\d+)\)", str(error))
        where = f" en la línea {position[1]}, columna {position[2]}" if position else ""
        raise ValueError(f"TOML inválido{where}") from None


def plan_codex(current: bytes | None) -> bytes | None:
    # Se añaden tablas al final para conservar comentarios, orden y formato.
    original = b"" if current is None else current
    text = original.decode("utf-8-sig")
    entries = load_toml(text).get("mcp_servers", {})
    if not isinstance(entries, dict):
        raise ValueError("mcp_servers debe ser una tabla")
    missing = [server for server in SERVERS if not registered(server, entries)]
    if not missing:
        return None
    newline = "\r\n" if "\r\n" in text else "\n"
    blocks = []
    for server in missing:
        lines = [f"[mcp_servers.{server.codex_name}]"]
        lines += [f"{key} = {json.dumps(value)}" for key, value in launch_settings(server).items()]
        blocks.append(newline.join(lines) + newline)
    addition = newline.join(blocks)
    if text:
        addition = (newline if text.endswith("\n") else newline * 2) + addition
    try:
        load_toml(text + addition)
    except ValueError:
        # Por ejemplo, mcp_servers = { ... } es una tabla cerrada.
        raise ValueError("mcp_servers no admite añadir tablas; usa [mcp_servers.<nombre>]") from None
    return original + addition.encode("utf-8")


def plan_mcp(root: Path) -> dict[str, bytes]:
    """Devuelve {ruta relativa: contenido completo} para lo que debe cambiar.

    Valida ambos archivos antes de devolver nada. Lanza LifecycleError (o su
    subclase McpConfigError) ante enlaces o configuración que no pueda fusionar.
    """
    plan = {}
    for name, planner in ((CLAUDE_CONFIG, plan_claude), (CODEX_CONFIG, plan_codex)):
        current = lifecycle.read_file(Path(root).absolute() / name)
        try:
            content = planner(None if current is None else current.content)
        except UnicodeError:
            raise McpConfigError(f"{name}: la codificación debe ser UTF-8 válida") from None
        except RecursionError:
            raise McpConfigError(f"{name}: anidamiento excesivo") from None
        except ValueError as error:
            raise McpConfigError(f"{name}: {error}") from None
        if content is not None:
            plan[name] = content
    return plan
