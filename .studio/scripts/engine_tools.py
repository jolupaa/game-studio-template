"""Project-scoped engine tools shared by setup and the installation commands."""

import json
from pathlib import Path
import stat

import engine_mcp
import engine_packages
import engine_skills
from lifecycle import Change, File, read_file, validate_dirs


def options(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--skip-downloads", action="store_true",
                       help="Install project skills and configuration without fetching runtime packages")
    group.add_argument("--blender-user-addon", action="store_true",
                       help="Also install the paired Blender add-on in the user's Blender profile")


def plan(root: Path, distribution=None):
    for directory in engine_skills.CLIENT_ROOTS:
        validate_dirs(root / directory)
    packs = None if distribution is None else {
        name: entry.content for name, entry in distribution.items()
        if name.startswith(".studio/integrations/skill-packs/")
    }
    skill_files = engine_skills.plan(root, pack_files=packs)
    skills = {name: content for name, (content, _) in skill_files.items()}
    shared_paths = [engine_mcp.CLAUDE_CONFIG, engine_mcp.CODEX_CONFIG, engine_packages.UNITY_MANIFEST,
                    *(p.name for p in root.glob("*.uproject"))]
    snapshots = {name: read_file(root / name) for name in shared_paths}
    configs = engine_mcp.plan_mcp(root)
    bridges = engine_packages.plan_packages(root)
    changes = []
    for paths in (skills, configs, bridges):
        for name, content in sorted(paths.items()):
            path = Path(name)
            if path.is_absolute() or ".." in path.parts or ".git" in path.parts:
                raise ValueError(f"Unexpected engine tool path: {name}")
            before = snapshots[name] if name in snapshots else read_file(root / path)
            mode = before.mode if before else 0o644
            if name in skills:
                _, origin = skill_files[name]
                if before is not None:
                    raise ValueError(f"Skill file appeared during installation: {name}. Retry the preview.")
                if origin:
                    mode = (distribution[origin].mode if distribution is not None
                            else stat.S_IMODE((engine_skills.SOURCE / origin).stat().st_mode))
            after = File(content, mode)
            if before != after:
                changes.append(Change(name, before, after))
    return changes


def runtime(root: Path, args, *, apply: bool):
    if args.skip_downloads:
        print("Runtime downloads skipped. Run setup in this checkout to install them later.")
    elif apply:
        report = engine_packages.install_packages(root, blender_user_addon=args.blender_user_addon)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(engine_packages.preview_packages(root), ensure_ascii=False, indent=2))
        if args.blender_user_addon:
            print("Applying this plan will also install the paired add-on in your Blender profile.")
