import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import engine_skills

SOURCE = Path(__file__).resolve().parents[2]
PACKS = SOURCE / engine_skills.PACKS_PATH
ROLES = {"director", "designer", "developer", "artist", "qa", "adversarial"}
ADVERSARIAL = {
    "adversarial-playtesting", "gameplay-exploit-discovery", "physics-and-collision-testing",
    "progression-breaking", "save-state-integrity", "gameplay-stress-testing",
    "property-based-testing", "fuzz-testing", "mutation-testing", "fault-injection",
    "multiplayer-security-testing", "game-economy-exploitation-testing",
}
FIXTURE_TIMEOUT = 60


class EngineSkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skills = engine_skills.load_skills()
        cls.manifest = json.loads((PACKS / "packs.json").read_text(encoding="utf-8"))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    # Packs and provenance

    def test_packs_are_licensed_and_pinned(self):
        for pack in self.manifest["packs"]:
            if pack.get("origin") == "studio":
                continue  # propio: ver test_studio_pack_provenance_is_honest
            self.assertRegex(pack["repository"], r"^https://github\.com/[\w.-]+/[\w.-]+$")
            self.assertRegex(pack["commit"], r"^[0-9a-f]{40}$")
            self.assertIn(pack["license"], {"MIT", "Apache-2.0"})
            for name in pack["license_files"]:
                text = (PACKS / pack["id"] / name).read_text(encoding="utf-8")
                self.assertTrue(text.strip())
            license_text = (PACKS / pack["id"] / "LICENSE").read_text(encoding="utf-8")
            expected = "Apache License" if pack["license"] == "Apache-2.0" else "MIT License"
            self.assertIn(expected, license_text)

    def test_studio_pack_provenance_is_honest(self):
        studio = [p for p in self.manifest["packs"] if p.get("origin") == "studio"]
        self.assertEqual([p["id"] for p in studio], ["adversarial"])
        pack = studio[0]
        self.assertNotIn("repository", pack)
        self.assertNotIn("commit", pack)
        self.assertEqual(pack["license_files"], [])
        self.assertIsNone(pack["license"])
        for reference in pack["design_references"]:
            self.assertRegex(reference["repository"], r"^https://github\.com/[\w.-]+/[\w.-]+$")
            self.assertRegex(reference["commit"], r"^[0-9a-f]{40}$")
            self.assertIn("no", reference["use"].lower())
        ids = {i for i, s in self.skills.items() if s.pack["id"] == "adversarial"}
        self.assertEqual(ids, ADVERSARIAL)
        files = engine_skills.plan_skills(self.root)
        text = files[".claude/skills/fuzz-testing/PROVENANCE.md"].decode()
        self.assertIn("no upstream repository", text)
        self.assertIn("none pinned", text)
        self.assertNotRegex(text, r"Commit: [0-9a-f]{40}")
        self.assertNotIn(".claude/skills/fuzz-testing/UPSTREAM-LICENSE.txt", files)

    def test_adversarial_skills_are_complete_and_game_only(self):
        sections = ("## Procedure", "## Engine", "## Verification", "## Failure patterns", "## Limits", "## Done when")
        offensive = re.compile(
            r"\b(nmap|metasploit|burp|sqlmap|scapy|wireshark|afl\+\+|libfuzzer|honggfuzz|cheat engine|"
            r"packet (?:crafting|injection)|exploit (?:kit|payload)|shellcode)\b", re.I,
        )
        for skill_id in ADVERSARIAL:
            skill = self.skills[skill_id]
            text = skill.files["SKILL.md"][0].decode("utf-8")
            head = text.split("\n---", 1)[0]
            self.assertRegex(head, r"\bNot\s", skill_id)  # cada descripción dice qué no cubre
            for section in sections:
                self.assertIn(section, text, f"{skill_id}: {section}")
            scripts = [r for r in skill.files if r.startswith("scripts/") and r.endswith(".py")]
            self.assertEqual(len(scripts), 1, skill_id)
            self.assertIn(scripts[0], text, skill_id)
            for relative, (content, _) in skill.files.items():
                self.assertIsNone(offensive.search(content.decode("utf-8")), f"{skill_id}/{relative}")
                if relative.endswith(".py"):
                    source = content.decode("utf-8")
                    for banned in ("import socket", "import subprocess", "urllib", "http.client",
                                   "import requests", "os.system", "open(", "time.time", "datetime.now"):
                        if banned == "open(" and skill_id == "adversarial-playtesting":
                            continue  # lee el archivo de hallazgos que se le pasa, nada más
                        self.assertNotIn(banned, source, f"{skill_id}/{relative}: {banned}")
            referenced = {m for m in re.findall(r"`([a-z0-9-]+)`", text) if m in self.skills}
            self.assertLessEqual(referenced, set(engine_skills.ROLE_SKILLS["adversarial"]), skill_id)

    def test_adversarial_fixtures_catch_their_seeded_defect(self):
        for skill_id in sorted(ADVERSARIAL):
            skill = self.skills[skill_id]
            script = next(r for r in skill.files if r.startswith("scripts/") and r.endswith(".py"))
            args = ["--demo"] if skill_id == "adversarial-playtesting" else []
            with tempfile.TemporaryDirectory() as cwd:
                result = subprocess.run(
                    [sys.executable, "-I", str(SOURCE / skill.files[script][1]), *args],
                    cwd=cwd, capture_output=True, text=True, timeout=FIXTURE_TIMEOUT,
                )
            self.assertEqual(result.returncode, 0, f"{skill_id}: {result.stdout}{result.stderr}")
            self.assertIn("OK:", result.stdout, skill_id)
            again = subprocess.run(
                [sys.executable, "-I", str(SOURCE / skill.files[script][1]), *args],
                capture_output=True, text=True, timeout=FIXTURE_TIMEOUT, cwd=SOURCE,
            )
            self.assertEqual(again.stdout, result.stdout, f"{skill_id} is not deterministic")

    def test_every_skill_has_genuine_frontmatter(self):
        self.assertEqual(len(self.skills), 77)
        for skill_id, skill in self.skills.items():
            text = skill.files["SKILL.md"][0].decode("utf-8")
            self.assertTrue(text.startswith("---\n"), skill_id)
            head = text.split("\n---", 1)[0]
            self.assertEqual(engine_skills.frontmatter_name(text), skill_id)
            self.assertRegex(head, r"\ndescription:\s*\S", skill_id)

    def test_relative_markdown_references_resolve(self):
        link = re.compile(r"\]\(((?!https?:|#|mailto:)[^)\s#]+)")
        for skill_id, skill in self.skills.items():
            for relative, (content, _) in skill.files.items():
                if not relative.endswith(".md") or "template" in relative:
                    continue  # las plantillas enlazan documentos del proyecto que el usuario creará
                for target in link.findall(content.decode("utf-8", errors="replace")):
                    if (
                        "<" in target or target.startswith(("../../", "/"))
                        or not re.fullmatch(r"[\w./-]+", target)
                        or not ("/" in target or "." in target)
                    ):
                        continue  # código, rutas de ejemplo y documentos del repositorio original
                    resolved = os.path.normpath(os.path.join(os.path.dirname(relative), target))
                    if resolved.startswith(".."):
                        sibling = resolved.split(os.sep)[1]
                        self.assertIn(sibling, self.skills, f"{skill_id}/{relative} -> {target}")
                    else:
                        self.assertTrue(
                            resolved in skill.files or any(f.startswith(resolved + "/") for f in skill.files),
                            f"{skill_id}/{relative} -> {target}",
                        )

    def test_vendored_material_is_portable(self):
        private = re.compile(
            r"/home/\w|/Users/(?!dev/)\w|[A-Z]:\\\\Users\\\\|@gmail\.com|sk-[A-Za-z0-9]{20}|ghp_[A-Za-z0-9]{20}"
            + (f"|{re.escape(str(Path.home()))}/" if len(str(Path.home())) > 1 else "")
        )
        for path in PACKS.rglob("*"):
            rel = path.relative_to(SOURCE).as_posix()
            self.assertFalse(any(p.startswith(".") or p == "__pycache__" for p in path.relative_to(PACKS).parts), rel)
            self.assertFalse(path.is_symlink(), rel)
            if path.is_file():
                self.assertIsNone(private.search(path.read_text(encoding="utf-8", errors="replace")), rel)

    def test_upstream_executable_bits_are_kept(self):
        script = PACKS / "create-3d-model/skills/create-3d-model/references/modules/atlas-uv-fitting/scripts/atlas_region_mapper.py"
        self.assertTrue(script.stat().st_mode & stat.S_IXUSR)
        tracked = subprocess.run(
            ["git", "ls-files", "-s", "--", script.relative_to(SOURCE).as_posix()],
            cwd=SOURCE, capture_output=True, text=True,
        ).stdout
        if tracked:
            self.assertTrue(tracked.startswith("100755"))

    # Roles

    def test_role_skills_are_distinct_and_bundled(self):
        self.assertEqual(set(engine_skills.ROLE_SKILLS), ROLES)
        self.assertEqual(set(engine_skills.LOCAL_ROLE_SKILLS), ROLES)
        seen = set()
        reused = set(engine_skills.REUSED_BY_ADVERSARIAL)
        for role, ids in engine_skills.ROLE_SKILLS.items():
            self.assertTrue(ids, role)
            self.assertEqual(len(ids), len(set(ids)), role)
            primary = set(ids) - (reused if role == "adversarial" else ADVERSARIAL)
            self.assertFalse(seen & primary, role)  # cada skill tiene un único rol principal
            seen |= primary
            for skill_id in ids:
                self.assertIn(skill_id, self.skills, f"{role}: {skill_id}")
        self.assertEqual(seen, set(self.skills))
        adversarial = set(engine_skills.ROLE_SKILLS["adversarial"])
        self.assertEqual(adversarial - reused, ADVERSARIAL)
        self.assertFalse(reused & ADVERSARIAL)
        self.assertTrue(reused <= seen - ADVERSARIAL)  # solo comparte skills con otro rol principal
        for engine in ("godot-gdscript", "unity-mcp-orchestrator", "unreal-mcp"):
            self.assertIn(engine, engine_skills.ROLE_SKILLS["developer"])
        self.assertIn("create-3d-model", engine_skills.ROLE_SKILLS["artist"])
        self.assertIn("godot-gdscript-headless-testing", engine_skills.ROLE_SKILLS["qa"])
        self.assertIn("game-docs", engine_skills.ROLE_SKILLS["director"])
        self.assertIn("adversarial-playtesting", engine_skills.ROLE_SKILLS["director"])
        for role in ("designer", "developer", "artist", "qa"):
            self.assertTrue(ADVERSARIAL.intersection(engine_skills.ROLE_SKILLS[role]), role)
        self.assertIn("level-design", engine_skills.ROLE_SKILLS["designer"])
        local = {i for ids in engine_skills.LOCAL_ROLE_SKILLS.values() for i in ids}
        self.assertFalse(local & set(self.skills))

    # Planning

    def test_plan_covers_both_clients_without_writing(self):
        files = engine_skills.plan_skills(self.root)
        self.assertEqual(list(self.root.iterdir()), [])
        for client in engine_skills.CLIENT_ROOTS:
            for skill_id, skill in self.skills.items():
                base = f"{client}/{skill_id}"
                self.assertEqual(files[f"{base}/SKILL.md"], skill.files["SKILL.md"][0])
                self.assertIn(f"{base}/PROVENANCE.md", files)
                if skill.pack.get("origin") == "studio":
                    self.assertNotIn(f"{base}/UPSTREAM-LICENSE.txt", files)
                    continue
                self.assertIn(b"Apache License" if skill.pack["license"] == "Apache-2.0" else b"MIT License",
                              files[f"{base}/UPSTREAM-LICENSE.txt"])
        provenance = files[".claude/skills/godot-gdscript/PROVENANCE.md"].decode()
        self.assertIn("gamedev-skills/awesome-gamedev-agent-skills", provenance)
        self.assertIn("Not made, affiliated with or endorsed by the Godot Foundation", provenance)
        self.assertIn(".agents/skills/godot-gdscript/UPSTREAM-NOTICE.txt", files)
        self.assertIn(".claude/skills/create-3d-model/references/modules/atlas-uv-fitting/scripts/atlas_region_mapper.py", files)
        for client in engine_skills.CLIENT_ROOTS:
            self.assertIn(f"{client}/multiplayer-security-testing/scripts/authority_checks.py", files)

    def test_sources_map_back_to_template(self):
        files = engine_skills.plan(self.root)
        for dest, (content, origin) in files.items():
            if origin is None:
                self.assertIn(dest.rsplit("/", 1)[1], engine_skills.GENERATED)
            else:
                self.assertTrue(origin.startswith(engine_skills.PACKS_PATH + "/"), origin)
                self.assertEqual((SOURCE / origin).read_bytes(), content)
        sources = engine_skills.plan_skill_sources(self.root)
        self.assertEqual(set(sources), set(engine_skills.plan_skills(self.root)))

    def test_pack_files_from_head_are_used(self):
        disk = engine_skills._disk_files(SOURCE)
        packed = {path: content for path, content in disk.items()}
        packed[f"{engine_skills.PACKS_PATH}/gamedev/skills/godot-gdscript/SKILL.md"] = (
            b"---\nname: godot-gdscript\ndescription: from HEAD\n---\n"
        )
        files = engine_skills.plan_skills(self.root, pack_files=packed)
        self.assertEqual(files[".agents/skills/godot-gdscript/SKILL.md"].split(b"\n")[2], b"description: from HEAD")
        with self.assertRaises(engine_skills.SkillPackError):
            engine_skills.plan_skills(self.root, pack_files={})

    def test_existing_custom_skill_is_respected_whole(self):
        self.write(".claude/skills/godot-gdscript/SKILL.md", "---\nname: godot-gdscript\ndescription: mine\n---\n")
        self.write(".agents/skills/my-unity/SKILL.md", "---\nname: unity-mcp-orchestrator\ndescription: mine\n---\n")
        self.write(".agents/skills/Create-3D-Model/notes.txt", "custom, no SKILL.md")
        files = engine_skills.plan_skills(self.root)
        self.assertFalse(any(p.startswith(".claude/skills/godot-gdscript/") for p in files))
        self.assertTrue(any(p.startswith(".agents/skills/godot-gdscript/") for p in files))
        self.assertFalse(any(p.startswith(".agents/skills/unity-mcp-orchestrator/") for p in files))
        self.assertTrue(any(p.startswith(".claude/skills/unity-mcp-orchestrator/") for p in files))
        self.assertFalse(any(p.lower().startswith(".agents/skills/create-3d-model/") for p in files))
        self.assertFalse(any(p.startswith(".agents/skills/my-unity/") for p in files))

    def test_plan_is_empty_after_install(self):
        for path, content in engine_skills.plan_skills(self.root).items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        self.assertEqual(engine_skills.plan_skills(self.root), {})

    def test_unsafe_client_directories_are_skipped(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        (self.root / ".claude").mkdir()
        (self.root / ".claude/skills").symlink_to(outside.name, target_is_directory=True)
        self.write(".agents", "not a directory")
        self.assertEqual(engine_skills.plan_skills(self.root), {})

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires FIFOs")
    def test_nonregular_descriptors_are_not_read(self):
        (self.root / ".claude/skills/rpg").mkdir(parents=True)
        os.mkfifo(self.root / ".claude/skills/rpg/SKILL.md")
        os.mkfifo(self.root / ".claude/skills/puzzle")
        taken = engine_skills.existing_skill_ids(self.root / ".claude/skills")
        self.assertEqual(taken, {"rpg", "puzzle"})
        self.assertEqual(engine_skills.existing_skill_ids(self.root / ".claude/skills", installed_only=True), set())

    def test_linked_project_skills_occupy_their_name_only(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        target = Path(outside.name) / "elsewhere"
        target.mkdir()
        (target / "SKILL.md").write_text("---\nname: unity-mcp-orchestrator\ndescription: x\n---\n", encoding="utf-8")
        (self.root / ".agents/skills").mkdir(parents=True)
        (self.root / ".agents/skills/godot-gdscript").symlink_to(target, target_is_directory=True)
        self.write(".agents/skills/rpg/SKILL.md", "")
        (self.root / ".agents/skills/rpg/SKILL.md").unlink()
        (self.root / ".agents/skills/rpg/SKILL.md").symlink_to(target / "SKILL.md")
        taken = engine_skills.existing_skill_ids(self.root / ".agents/skills")
        self.assertEqual(taken, {"godot-gdscript", "rpg"})
        files = engine_skills.plan_skills(self.root)
        self.assertFalse(any(p.startswith(".agents/skills/godot-gdscript/") for p in files))
        self.assertIn(".agents/skills/unity-mcp-orchestrator/SKILL.md", files)

    def test_descriptor_reads_are_bounded(self):
        self.write(".claude/skills/big/SKILL.md", "---\nname: rpg\n" + "x" * (engine_skills.FRONTMATTER_LIMIT * 2))
        self.assertIn("rpg", engine_skills.existing_skill_ids(self.root / ".claude/skills"))
        text = engine_skills.read_descriptor(self.root / ".claude/skills/big/SKILL.md", follow_links=False)
        self.assertEqual(len(text), engine_skills.FRONTMATTER_LIMIT)

    def test_local_role_skills_follow_linked_user_skills(self):
        self.write("agents/blender-rules/SKILL.md", "---\nname: blender-rules\ndescription: x\n---\n")
        (self.root / "claude").mkdir()
        (self.root / "claude/blender-rules").symlink_to(self.root / "agents/blender-rules", target_is_directory=True)
        found = engine_skills.local_role_skills([self.root / "claude"])
        self.assertEqual(found["artist"], ("blender-rules",))

    def test_local_role_skills_only_reports_installed_ids(self):
        home_claude = self.root / "claude"
        shared = self.root / "agents"
        self.write("claude/blender-rules/SKILL.md", "---\nname: blender-rules\ndescription: x\n---\n")
        self.write("agents/unreal-5-9/SKILL.md", "---\nname: unreal-5-9\ndescription: x\n---\n")
        self.write("agents/blender-bake-high-to-low/README.md", "no skill here")
        found = engine_skills.local_role_skills([home_claude, str(shared), self.root / "missing"])
        self.assertEqual(found["artist"], ("blender-rules",))
        self.assertEqual(found["developer"], ("unreal-5-9",))
        self.assertEqual(found["qa"], ())
        self.assertEqual(found["adversarial"], ("unreal-5-9",))
        self.assertEqual(set(found), ROLES)


if __name__ == "__main__":
    unittest.main()
