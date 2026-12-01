"""Planificación de skills de motor y de rol para Claude Code y Codex.

Packs públicos y con licencia redistribuible viven en
``.studio/integrations/skill-packs/<pack>/skills/<id>/`` sin modificar. Los packs con
``"origin": "studio"`` son propios de la plantilla: no tienen repositorio ni commit de
origen y su procedencia lo dice así. Este módulo solo calcula qué archivos faltan en el
proyecto; no escribe nada.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat

PACKS_PATH = ".studio/integrations/skill-packs"
MANIFEST = f"{PACKS_PATH}/packs.json"
CLIENT_ROOTS = (".claude/skills", ".agents/skills")
SOURCE = Path(__file__).resolve().parents[2]

GENERATED = ("PROVENANCE.md", "UPSTREAM-LICENSE.txt", "UPSTREAM-NOTICE.txt")

# Skills de otros roles que el pack adversarial cita por nombre. El rol adversarial las
# comparte; cada una sigue teniendo su rol principal.
REUSED_BY_ADVERSARIAL: tuple[str, ...] = (
    "godot-gdscript-headless-testing", "save-systems", "physics-tuning", "godot-physics",
    "unity-physics", "godot-multiplayer", "performance-optimization", "unity-input-system",
    "unreal-enhanced-input", "godot-resources", "unity-scriptableobjects", "unity-mcp-orchestrator",
    "unreal-mcp", "unreal-cpp-gameplay", "procedural-gen", "rpg", "survival-crafting", "card-game",
)

ROLE_SKILLS: dict[str, tuple[str, ...]] = {
    "director": (
        "adversarial-playtesting",
        "game-docs", "prototype-fast", "game-jam", "steam-publish", "itch-publish",
    ),
    "designer": (
        "progression-breaking", "game-economy-exploitation-testing",
        "level-design", "game-feel", "game-ui-ux", "dialogue-systems", "procedural-gen",
        "platformer", "roguelike", "rpg", "fps-shooter", "tower-defense", "card-game",
        "visual-novel", "survival-crafting", "puzzle",
    ),
    "developer": (
        "property-based-testing", "save-state-integrity",
        "godot-gdscript", "godot-nodes-scenes", "godot-signals-groups", "godot-2d-movement",
        "godot-tilemap", "godot-physics", "godot-ui-control", "godot-3d-essentials",
        "godot-resources", "godot-audio", "godot-multiplayer", "godot-csharp",
        "unity-mcp-orchestrator", "unity-csharp-scripting", "unity-input-system",
        "unity-physics", "unity-scriptableobjects", "unity-tilemap-2d", "unity-navmesh",
        "unreal-mcp", "create-toolset", "unreal-skill", "unreal-cpp-gameplay",
        "unreal-blueprints", "unreal-enhanced-input", "unreal-behavior-trees",
        "input-systems", "physics-tuning", "camera-systems", "save-systems", "game-ai",
        "ai-behavior-trees-utility-ai",
    ),
    "artist": (
        "physics-and-collision-testing",
        "create-3d-model", "create-game-assets", "shader-programming", "audio-design",
        "godot-shaders", "godot-animation", "unity-animation", "unreal-niagara",
    ),
    "qa": (
        "adversarial-playtesting", "save-state-integrity",
        "godot-gdscript-headless-testing", "godot-export", "unity-build-pipeline",
        "unity-build-size", "unreal-packaging", "performance-optimization",
    ),
    "adversarial": (
        # This role owns the independent testing pass and can use all twelve methods.
        "adversarial-playtesting", "gameplay-exploit-discovery", "physics-and-collision-testing",
        "progression-breaking", "save-state-integrity", "gameplay-stress-testing",
        "property-based-testing", "fuzz-testing", "mutation-testing", "fault-injection",
        "multiplayer-security-testing", "game-economy-exploitation-testing",
        *REUSED_BY_ADVERSARIAL,
    ),
}

# Skills personales que este equipo usa si ya están instaladas en la máquina.
# No se redistribuyen: Blender Developer Tools es CC BY-NC-ND 4.0 y unreal-5-9
# no publica fuente ni licencia. Se invocan por su ID nativo.
LOCAL_ROLE_SKILLS: dict[str, tuple[str, ...]] = {
    "director": (),
    "designer": (),
    "developer": ("unreal-5-9",),
    "artist": (
        "blender-rules", "blender-ai-mesh-cleanup", "blender-bake-high-to-low",
        "blender-engine-export-presets", "blender-geometry-nodes-python",
        "blender-headless-batch-scripting", "blender-mesh-editing-and-bmesh",
        "blender-porting-to-blender-5", "blender-procedural-materials-and-shaders",
    ),
    "qa": (),
    "adversarial": ("unreal-5-9",),
}

SKILL_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


class SkillPackError(Exception):
    pass


@dataclass(frozen=True)
class Skill:
    id: str
    pack: dict
    files: dict[str, tuple[bytes, str]]  # ruta relativa -> (contenido, ruta de plantilla)


def _visible(parts: Iterable[str]) -> bool:
    return all(
        part and not part.startswith(".") and part != "__pycache__" and not part.endswith((".pyc", ".pyo"))
        for part in parts
    )


def _disk_files(source: Path) -> dict[str, bytes]:
    base = source / PACKS_PATH
    files = {}
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if _visible([d]))
        for name in sorted(filenames):
            path = Path(dirpath, name)
            if _visible([name]) and path.is_file() and not path.is_symlink():
                files[path.relative_to(source).as_posix()] = path.read_bytes()
    return files


def frontmatter_name(text: bytes | str) -> str | None:
    if isinstance(text, bytes):
        text = text.decode("utf-8", errors="replace")
    lines = text.lstrip("﻿").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() == "---":
            return None
        match = re.match(r"name:\s*(.*?)\s*$", line)
        if match:
            return match[1].strip("'\"") or None
    return None


def load_skills(*, pack_files: Mapping[str, bytes] | None = None, source: Path = SOURCE) -> dict[str, Skill]:
    """Devuelve las skills empaquetadas por ID, desde ``pack_files`` o desde disco."""
    files = dict(pack_files) if pack_files is not None else _disk_files(source)
    if MANIFEST not in files:
        raise SkillPackError(f"Falta {MANIFEST}")
    manifest = json.loads(files[MANIFEST].decode("utf-8"))
    skills: dict[str, Skill] = {}
    for pack in manifest["packs"]:
        prefix = f"{PACKS_PATH}/{pack['id']}/skills/"
        for name in pack["license_files"]:
            if f"{PACKS_PATH}/{pack['id']}/{name}" not in files:
                raise SkillPackError(f"El pack {pack['id']} no incluye {name}")
        grouped: dict[str, dict[str, tuple[bytes, str]]] = {}
        for path, content in files.items():
            if not path.startswith(prefix):
                continue
            parts = PurePosixPath(path[len(prefix):]).parts
            if len(parts) < 2 or not _visible(parts):
                continue
            grouped.setdefault(parts[0], {})["/".join(parts[1:])] = (content, path)
        for skill_id, skill_files in sorted(grouped.items()):
            if not SKILL_ID.fullmatch(skill_id):
                raise SkillPackError(f"ID de skill inválido: {skill_id}")
            if skill_id in skills:
                raise SkillPackError(f"Skill duplicada entre packs: {skill_id}")
            if "SKILL.md" not in skill_files:
                raise SkillPackError(f"{skill_id} no tiene SKILL.md")
            if frontmatter_name(skill_files["SKILL.md"][0]) != skill_id:
                raise SkillPackError(f"El nombre declarado de {skill_id} no coincide con su carpeta")
            skills[skill_id] = Skill(skill_id, pack, skill_files)
    return skills


def _pack_file(files_source: Mapping[str, bytes] | None, source: Path, pack_id: str, name: str) -> bytes | None:
    path = f"{PACKS_PATH}/{pack_id}/{name}"
    if files_source is not None:
        return files_source.get(path)
    try:
        return (source / path).read_bytes()
    except OSError:
        return None


def provenance(skill: Skill) -> bytes:
    pack = skill.pack
    if pack.get("origin") == "studio":
        lines = [
            f"# Provenance: {skill.id}",
            "",
            f"- Pack: {pack['title']}",
            "- Source: authored in the studio template; no upstream repository",
            "- Commit: none pinned; versioned with the template's own Git history",
            f"- License: {pack['license'] or 'no separate license file'}",
            f"- Copyright: {pack['copyright']}",
            "",
            pack["note"],
            "",
        ]
        for reference in pack.get("design_references", ()):
            lines.append(
                f"- Design reference, not copied: {reference['repository']} "
                f"at {reference['commit']} ({reference['license']}). {reference['use']}"
            )
        lines += [
            "",
            "Installed by the studio template from .studio/integrations/skill-packs. "
            "Delete or replace this directory to use your own version; the studio never overwrites an existing skill.",
            "",
        ]
        return "\n".join(lines).encode("utf-8")
    version = f" ({pack['version']})" if pack.get("version") else ""
    lines = [
        f"# Provenance: {skill.id}",
        "",
        f"- Pack: {pack['title']}{version}",
        f"- Source: {pack['repository']}",
        f"- Commit: {pack['commit']}",
        f"- License: {pack['license']} (see UPSTREAM-LICENSE.txt)",
        f"- Copyright: {pack['copyright']}",
        "",
        pack["note"],
        "",
        "Installed by the studio template from .studio/integrations/skill-packs. "
        "Delete or replace this directory to use your own version; the studio never overwrites an existing skill.",
        "",
    ]
    return "\n".join(lines).encode("utf-8")


def _client_dir(root: Path, client: str) -> Path | None:
    """Devuelve el directorio del cliente si es seguro escribir en él."""
    current = root
    for part in PurePosixPath(client).parts:
        current = current / part
        if current.is_symlink() or (os.path.lexists(current) and not current.is_dir()):
            return None
    return current


FRONTMATTER_LIMIT = 64 * 1024


def read_descriptor(path: Path, *, follow_links: bool) -> bytes | None:
    """Lee como mucho el inicio de un SKILL.md regular; ignora FIFOs, dispositivos y enlaces."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    if not follow_links:
        flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        info = os.stat(path) if follow_links else os.lstat(path)
        if not stat.S_ISREG(info.st_mode):
            return None
        descriptor = os.open(path, flags)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            return None
        return os.read(descriptor, FRONTMATTER_LIMIT)
    except OSError:
        return None
    finally:
        os.close(descriptor)


def existing_skill_ids(directory: Path, *, installed_only: bool = False, follow_links: bool = False) -> set[str]:
    """IDs ocupados en un directorio de skills: nombres de entrada y nombres declarados.

    Sin ``follow_links`` un enlace ocupa su nombre pero no se lee su destino, así que
    nada fuera del checkout se abre. Con ``installed_only`` solo cuentan las entradas
    que contienen un SKILL.md regular.
    """
    taken: set[str] = set()
    try:
        entries = list(os.scandir(directory))
    except OSError:
        return taken
    for entry in entries:
        if not installed_only:
            taken.add(entry.name.casefold())
        try:
            is_dir = entry.is_dir(follow_symlinks=follow_links)
        except OSError:
            continue
        if not is_dir:
            continue
        text = read_descriptor(Path(entry.path, "SKILL.md"), follow_links=follow_links)
        if text is None:
            continue
        taken.add(entry.name.casefold())
        name = frontmatter_name(text)
        if name:
            taken.add(name.casefold())
    return taken


def plan(
    root: Path,
    *,
    pack_files: Mapping[str, bytes] | None = None,
    source: Path = SOURCE,
) -> dict[str, tuple[bytes, str | None]]:
    """Plan en una pasada: destino -> (contenido, ruta de plantilla o None si es generado)."""
    root = Path(root)
    skills = load_skills(pack_files=pack_files, source=source)
    licenses: dict[tuple[str, str], bytes | None] = {}
    result: dict[str, tuple[bytes, str | None]] = {}
    for client in CLIENT_ROOTS:
        directory = _client_dir(root, client)
        if directory is None:
            continue
        taken = existing_skill_ids(directory)
        for skill in skills.values():
            if skill.id.casefold() in taken:
                continue
            base = f"{client}/{skill.id}"
            for relative, (content, origin) in sorted(skill.files.items()):
                result[f"{base}/{relative}"] = (content, origin)
            pack_id = skill.pack["id"]
            extra = {"PROVENANCE.md": provenance(skill)}
            for generated, name in (("UPSTREAM-LICENSE.txt", "LICENSE"), ("UPSTREAM-NOTICE.txt", "NOTICE")):
                key = (pack_id, name)
                if key not in licenses:
                    licenses[key] = _pack_file(pack_files, source, pack_id, name)
                if licenses[key] is not None:
                    extra[generated] = licenses[key]
            for name, content in extra.items():
                if name not in skill.files:
                    result[f"{base}/{name}"] = (content, None)
    return result


def plan_skills(root: Path, *, pack_files: Mapping[str, bytes] | None = None) -> dict[str, bytes]:
    """Archivos de skills que faltan en ``root``: ruta relativa -> contenido. No escribe nada."""
    return {path: content for path, (content, _) in plan(root, pack_files=pack_files).items()}


def plan_skill_sources(root: Path, *, pack_files: Mapping[str, bytes] | None = None) -> dict[str, str | None]:
    """Igual que ``plan_skills`` pero con la ruta de plantilla de cada archivo (None si es generado)."""
    return {path: origin for path, (_, origin) in plan(root, pack_files=pack_files).items()}


def local_role_skills(
    skill_roots: Iterable[Path | str],
    roles: Mapping[str, Iterable[str]] = LOCAL_ROLE_SKILLS,
) -> dict[str, tuple[str, ...]]:
    """IDs opcionales de ``roles`` presentes en alguno de los directorios de skills dados.

    ``skill_roots`` son directorios que contienen skills, p. ej. ``~/.claude/skills`` o
    ``<proyecto>/.agents/skills``. Solo lee; nunca copia skills personales.
    """
    present: set[str] = set()
    for directory in skill_roots:
        present |= existing_skill_ids(Path(directory).expanduser(), installed_only=True, follow_links=True)
    return {role: tuple(i for i in ids if i.casefold() in present) for role, ids in roles.items()}
