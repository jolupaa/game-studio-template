# Engine and role skill packs

These are redistributable Agent Skills that the studio installs into a project for Claude Code (`.claude/skills/<id>/`) and Codex (`.agents/skills/<id>/`). `packs.json` pins each third-party pack to its source repository, commit and license. Each third-party `<pack>/skills/<id>/` folder holds the upstream files without changes. Upstream executable bits are kept.

`.studio/scripts/engine_skills.py` plans the install and does not write anything:

- `plan_skills(root, *, pack_files=None)` returns the relative path and bytes of each missing file. `pack_files` maps template paths to committed bytes. Without it, the packs are read from disk.
- `plan_skill_sources(root, *, pack_files=None)` returns the template path behind each planned file, so file modes can be copied. Generated files map to `None`.
- `plan(root, ...)` computes both in one pass.

Each installed skill also gets `PROVENANCE.md`, `UPSTREAM-LICENSE.txt` and, for packs that ship one, `UPSTREAM-NOTICE.txt`. A studio-authored pack (`"origin": "studio"`) has no upstream repository, commit or license file. Its `PROVENANCE.md` says so and lists the projects consulted as design references, so no upstream SHA is invented.

## Existing skills win

A skill is skipped for a client when that client's skills folder already holds an entry with the same ID, or a skill that declares that ID as its `name`. The planner never merges files into an existing skill. A symbolic link in a project skills folder takes its own name, and the planner does not follow it. It reads `SKILL.md` descriptors only when they are regular files, and reads at most 64 KiB of each. It also skips a client folder that is a symbolic link or not a directory. To take a newer upstream version, delete the installed folder and plan again.

## Packs

| Pack | Source | Commit | License | Skills |
| --- | --- | --- | --- | --- |
| `gamedev` | [gamedev-skills/awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills) (community, not affiliated with Godot, Unity or Epic) | `c6ca6c41` | Apache-2.0 | 16 Godot, 9 Unity, 6 Unreal, 15 disciplines, 9 genres, 5 workflows |
| `unreal-epic` | [EpicGames/unreal-engine-skills-for-claude-code-plugin](https://github.com/EpicGames/unreal-engine-skills-for-claude-code-plugin) 3.1.2 | `0e27bde2` | MIT | `unreal-mcp`, `create-toolset`, `unreal-skill` |
| `create-3d-model` | [CheshireJCat/create-3d-model-skill](https://github.com/CheshireJCat/create-3d-model-skill), adapted from RobLe3/cc-blender-skill | `df175e38` | MIT | `create-3d-model` (29 Blender modules) |
| `unity-mcp` | [CoplayDev/unity-mcp](https://github.com/CoplayDev/unity-mcp) v10.1.0 | `c14de1e6` | MIT | `unity-mcp-orchestrator` |
| `adversarial` | Studio-authored, no upstream | none | Template's own terms (no separate license file) | 12 adversarial game testing skills ([guide](../../../docs/ADVERSARIAL_SKILLS.md)) |

The `adversarial` pack was written for this template. Trail of Bits' `property-based-testing` and `mutation-testing` skills (CC-BY-SA-4.0, `149d7b21`) and Hypothesis (MPL-2.0, `3beed838`) were read as design references only. No text or code was copied from either, so their licenses do not apply to the pack. Each skill ships one standard-library Python fixture that runs in memory with a fixed seed and budget.

## Roles

`ROLE_SKILLS` in `engine_skills.py` assigns each bundled skill to exactly one primary role. The `adversarial` role also shares the skills listed in `REUSED_BY_ADVERSARIAL`, which its pack names:

- **director:** production planning and release
- **designer:** design disciplines and genres
- **developer:** Godot, Unity and Unreal engine work, including the MCP operator skills, and gameplay systems
- **artist:** 3D modeling, assets, shaders, VFX, animation and audio
- **qa:** headless tests, builds, exports, packaging and performance
- **adversarial:** the 12 `adversarial` pack skills, plus shared engine, save, physics, multiplayer, input, data and genre skills

## Skills that are not bundled

`LOCAL_ROLE_SKILLS` lists skills that roles use only when the machine already has them. `local_role_skills(skill_roots)` reports which of them are present in the given skills folders. The studio never copies them:

- `blender-*` (9 skills) from TMHSDigital/Blender-Developer-Tools. They are licensed CC BY-NC-ND 4.0, which forbids commercial use and derivatives, so they cannot ship in a game project template.
- `unreal-5-9` has no published source or license.
