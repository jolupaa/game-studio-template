#!/usr/bin/env python3
"""Entrada portable para la plantilla del estudio. Python 3.10+."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import configuration
import engine_tools
import gameplay_replay
import integrations
import lifecycle
import orchestration
import release_gate


ROOT = Path(__file__).resolve().parents[2]


def validate(root, online=False):
    team, settings = configuration.load_config(root)
    result = {"roles": {k: {f: r[f] for f in ("provider", "model", "effort")}
                        for k, r in team.items()}, "max_workers": settings["max_workers"],
              "role_skills": {key: role["skills"] for key, role in team.items()},
              "playtest_budget": settings["playtest_budget"]}
    for name in ("communication", "orchestration", "delegation", "security", "git", "quality"):
        if not (root / ".studio/protocols" / (name + ".md")).is_file():
            raise ValueError(f"Falta el protocolo {name}")
    if online:
        runtime = orchestration.call(root, "status")["runtime"]
        if not runtime["reachable"]:
            raise ValueError("La aplicación Orca no responde.")
        result["orca_version"] = runtime["appVersion"]
        verified = set()
        for role in team.values():
            model = tuple(role[k] for k in ("provider", "model", "effort"))
            if model not in verified:
                configuration.validate_launch(root, *model)
                verified.add(model)
        required = {"task-create": ["--spec-file", "--deps"], "worker-start": ["--worktree", "--effort", "--run"],
                    "worker-release": ["--dispatch"], "run-use": ["--id"]}
        for cmd, flags in required.items():
            help_text = subprocess.check_output([configuration.orca_binary(), "orchestration", cmd, "--help"], text=True)
            if any(flag not in help_text for flag in flags):
                raise ValueError(f"La CLI de Orca carece de una opción necesaria en {cmd}")
    return result


def setup(root, args):
    validate(root)
    changes = engine_tools.plan(root)
    lifecycle.print_changes(changes)
    binary = configuration.orca_binary()
    if not binary:
        raise ValueError("Configura ORCA_CLI_COMMAND con la CLI de Orca.")
    install = [binary, "skills", "install", "--skill", "orca-cli", "--skill", "orchestration"]
    subprocess.run([*install, "--dry-run"], cwd=root, check=True)
    if not args.preview:
        if changes:
            lifecycle.apply_plan(root, changes, False)
        subprocess.run(install, cwd=root, check=True)
    engine_tools.runtime(root, args, apply=not args.preview)
    print("Comprueba suscripciones y conexión con doctor y validate --online.")


def main():
    parser = argparse.ArgumentParser(description="Estudio de videojuegos en Orca")
    sub = parser.add_subparsers(dest="command", required=True)
    validate_parser = sub.add_parser("validate", help="Validar configuración y referencias")
    validate_parser.add_argument("--online", action="store_true", help="Verificar Orca, autenticación y modelos")
    setup_parser = sub.add_parser("setup", help="Install the studio's skills, engine MCP servers and editor bridges")
    setup_parser.add_argument("--preview", action="store_true", help="Show the setup plan without installing")
    engine_tools.options(setup_parser)
    sub.add_parser("doctor", help="Inventario local y autenticación sin credenciales")
    sub.add_parser("test", help="Ejecutar las pruebas aisladas de la infraestructura")
    lifecycle.register(sub, engine_tools=engine_tools)
    integrations.register(sub)
    orchestration.register(sub)
    gameplay_replay.register(sub)
    release_gate.register(sub)
    args = parser.parse_args()
    if hasattr(args, "handler"):
        return args.handler(args)
    if args.command == "test":
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run([sys.executable, "-m", "unittest", "discover",
                               "-s", str(ROOT / ".studio/tests"), "-v"], cwd=ROOT, env=env).returncode
    if args.command == "setup":
        return setup(ROOT, args)
    if args.command == "doctor":
        result = configuration.doctor(ROOT)
    elif args.command == "validate":
        result = validate(ROOT, args.online)
    else:
        team, settings = configuration.load_config(ROOT)
        if not settings["integrations"]["orca"]:
            raise ValueError("La integración Orca está desactivada en settings.yaml.")
        result = orchestration.operate(args, ROOT, team, settings)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, RuntimeError, lifecycle.LifecycleError, subprocess.SubprocessError) as exc:
        print(f"Estudio: {exc}", file=sys.stderr)
        sys.exit(1)
