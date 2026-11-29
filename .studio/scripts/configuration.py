"""Load studio configuration and probe local launch prerequisites without inference."""

from contextlib import suppress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading


class ConfigError(ValueError):
    """An invalid configuration or an unverified launch target."""


ROLE_NAMES = {
    "director": "Game Director & Executive Producer",
    "designer": "Game Designer",
    "developer": "Technical Director & Gameplay Developer",
    "artist": "Art & Content Director",
    "qa": "QA Engineer & Playtester",
    "adversarial": "Adversarial Playtester & Game Exploit Specialist",
}
PROVIDERS = {"codex", "claude"}
EFFORTS = ("low", "medium", "high", "xhigh", "max", "ultra")
CLAUDE_EFFORTS = ("low", "medium", "high", "xhigh", "max")
TOOLS = {"orca", "git", "shell", "read", "edit", "test", "browser", "imagegen"}
PERMISSIONS = {"workspace_write", "local_commit", "orchestrate", "publish", "additional_cost"}
TARGET_KEYS = {"provider", "model", "effort"}
ROLE_KEYS = TARGET_KEYS | {
    "name", "preferred", "fallback", "instructions", "responsibilities", "permissions",
    "tools", "skills", "mode", "activation", "restrictions", "max_instances",
}
MODEL_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}")
CODEX_MODEL_ID = re.compile(r"(?:gpt-[a-z0-9]|o[0-9])[a-z0-9._-]{0,78}")
ORCA_VERSION = re.compile(r"(?:orca\s+)?(\d+\.\d+\.\d+)(?:[-+][a-z0-9.-]+)?", re.I)
PROBE_TIMEOUT = 5


def _object_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("clave duplicada")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("constante fuera de JSON")


def _safe_path(root, relative):
    """Return a canonical location without traversing symlinks below the root."""
    path = root
    for segment in relative.split("/"):
        path /= segment
        if path.is_symlink():
            raise ConfigError(f"{relative}: se requiere una ruta sin enlaces simbólicos")
    return path


def _read_document(root, relative, optional=False):
    path = _safe_path(root, relative)
    if optional and not path.exists():
        return None
    if not path.is_file():
        raise ConfigError(f"{relative}: falta el archivo de configuración")
    try:
        result = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_object_pairs,
            parse_constant=_reject_constant,
        )
    except (OSError, ValueError, RecursionError):
        raise ConfigError(f"{relative}: se esperaba JSON estricto en UTF-8") from None
    if not isinstance(result, dict):
        raise ConfigError(f"{relative}: se esperaba un objeto")
    return result


def _merge(base, override, location):
    combined = base.copy()
    for key, value in override.items():
        if key not in base:
            raise ConfigError(f"{location}: clave desconocida {key!r}")
        if isinstance(value, dict) and isinstance(base[key], dict):
            value = _merge(base[key], value, f"{location}.{key}")
        combined[key] = value
    return combined


def _keys(value, allowed, location):
    if not isinstance(value, dict):
        raise ConfigError(f"{location}: se esperaba un objeto")
    differences = set(value) ^ set(allowed)
    if differences:
        raise ConfigError(f"{location}: faltan claves o hay claves desconocidas ({', '.join(sorted(differences))})")


def _choice(value, allowed, location):
    if not isinstance(value, str) or value not in allowed:
        raise ConfigError(f"{location}: valor no permitido")


def _integer(value, minimum, maximum, location):
    if type(value) is not int or value < minimum or (maximum is not None and value > maximum):
        limit = f"{minimum}–{maximum}" if maximum is not None else f">= {minimum}"
        raise ConfigError(f"{location}: se esperaba un entero ({limit})")


def _boolean_fields(value, policy, location):
    _keys(value, policy, location)
    for key, required in policy.items():
        actual = value[key]
        if type(actual) is not bool:
            raise ConfigError(f"{location}.{key}: se esperaba un booleano")
        if required is not None and actual != required:
            raise ConfigError(f"{location}.{key}: valor exigido por la política del estudio: {str(required).lower()}")


def _string_list(values, location, allowed=None, *, allow_empty=False):
    if not isinstance(values, list) or any(not isinstance(value, str) or not value.strip() for value in values):
        raise ConfigError(f"{location}: se esperaba una lista de cadenas no vacías")
    if allowed is None and not values and not allow_empty:
        raise ConfigError(f"{location}: se requiere al menos un elemento")
    if allowed is not None and (len(values) != len(set(values)) or not set(values) <= allowed):
        raise ConfigError(f"{location}: herramienta desconocida o duplicada")


def _target(provider, model, effort, location):
    _choice(provider, PROVIDERS, f"{location}.provider")
    identifier = CODEX_MODEL_ID if provider == "codex" else MODEL_ID
    if not isinstance(model, str) or not identifier.fullmatch(model):
        raise ConfigError(f"{location}.model: se requiere un ID de modelo válido")
    if provider == "codex" or effort is not None:
        _choice(effort, EFFORTS if provider == "codex" else CLAUDE_EFFORTS, f"{location}.effort")


def _validate_team(root, team):
    _keys(team, ROLE_NAMES, "team")
    for role, name in ROLE_NAMES.items():
        record = team[role]
        location = f"team.{role}"
        _keys(record, ROLE_KEYS, location)
        is_director = role == "director"
        _choice(record["name"], {name}, f"{location}.name")
        _choice(record["mode"], {"coordinator" if is_director else "worker"}, f"{location}.mode")
        _choice(record["activation"], {"session" if is_director else "on-demand"}, f"{location}.activation")
        _integer(record["max_instances"], 1, 1 if is_director else None, f"{location}.max_instances")
        _target(record["provider"], record["model"], record["effort"], location)
        instructions = f".studio/agents/{role}.md"
        _choice(record["instructions"], {instructions}, f"{location}.instructions")
        if not _safe_path(root, instructions).is_file():
            raise ConfigError(f"{instructions}: falta el archivo de instrucciones")

        preferred = record["preferred"]
        _keys(preferred, {"provider", "label"}, f"{location}.preferred")
        _choice(preferred["provider"], PROVIDERS, f"{location}.preferred.provider")
        if not isinstance(preferred["label"], str) or not preferred["label"].strip():
            raise ConfigError(f"{location}.preferred.label: se esperaba una etiqueta no vacía")
        fallback = record["fallback"]
        if fallback is not None:
            _keys(fallback, TARGET_KEYS, f"{location}.fallback")
            _target(fallback["provider"], fallback["model"], fallback["effort"], f"{location}.fallback")
            if fallback["provider"] != "codex":
                raise ConfigError(f"{location}.fallback.provider: el respaldo debe usar Codex")

        permissions = dict.fromkeys(PERMISSIONS)
        permissions.update(publish=False, additional_cost=False)
        if not is_director:
            permissions["orchestrate"] = False
        _boolean_fields(record["permissions"], permissions, f"{location}.permissions")
        for key in ("responsibilities", "restrictions"):
            _string_list(record[key], f"{location}.{key}")
        _string_list(record["tools"], f"{location}.tools", TOOLS)
        skills = record["skills"]
        _string_list(skills, f"{location}.skills", allow_empty=True)
        if len(set(skills)) != len(skills) or any(not MODEL_ID.fullmatch(skill) for skill in skills):
            raise ConfigError(f"{location}.skills: expected unique skill identifiers")


def _validate_settings(root, settings):
    booleans = {
        "git": {"worker_commits": None, "auto_push": False},
        "review": {"require_director_review": None, "require_qa_for_release": None},
        "integrations": {"orca": None, "github": None},
        "approval": {
            "allow_additional_cost": False,
            "require_subscription_auth": True,
            "require_external_action_approval": True,
            "require_destructive_action_approval": True,
        },
    }
    integers = {
        "max_workers": (1, None),
        "max_retries": (0, 10),
        "retry_backoff_seconds": (0, 3600),
        "task_timeout_minutes": (1, 1440),
    }
    paths = {"state_dir": ".studio/state", "project_dir": "studio-project"}
    extra = {"memory", "autonomy", "production", "playtest_budget"}
    _keys(settings, set(booleans) | set(integers) | set(paths) | extra, "settings")
    budget = settings["playtest_budget"]
    bounds = {"max_cases": (1, 256), "max_actions": (1, 1024), "wall_seconds": (1, 600),
              "memory_mib": (64, 8192), "output_kib": (1, 8192)}
    _keys(budget, set(bounds), "settings.playtest_budget")
    for key, (minimum, maximum) in bounds.items():
        _integer(budget[key], minimum, maximum, f"settings.playtest_budget.{key}")
    for key, policy in booleans.items():
        _boolean_fields(settings[key], policy, f"settings.{key}")
    for key, (minimum, maximum) in integers.items():
        _integer(settings[key], minimum, maximum, f"settings.{key}")
    for key, relative in paths.items():
        _choice(settings[key], {relative}, f"settings.{key}")
        path = _safe_path(root, relative)
        if path.exists() and not path.is_dir():
            raise ConfigError(f"settings.{key}: {relative} debe ser un directorio")
    memory = settings["memory"]
    _keys(memory, {"enabled", "scope"}, "settings.memory")
    if type(memory["enabled"]) is not bool:
        raise ConfigError("settings.memory.enabled: se esperaba un booleano")
    _choice(memory["scope"], {"studio", "project"}, "settings.memory.scope")
    _choice(settings["autonomy"], {"supervised", "delegated"}, "settings.autonomy")

    production = settings["production"]
    _keys(production, {"engine", "target_platforms", "asset_policy"}, "settings.production")
    engine = production["engine"]
    if engine is not None and (not isinstance(engine, str) or not engine.strip()):
        raise ConfigError("settings.production.engine: se esperaba null o un nombre no vacío")
    platforms = production["target_platforms"]
    _string_list(platforms, "settings.production.target_platforms", allow_empty=True)
    if len({platform.strip().casefold() for platform in platforms}) != len(platforms):
        raise ConfigError("settings.production.target_platforms: plataformas duplicadas")
    _choice(
        production["asset_policy"], {"original_only", "original_or_licensed"},
        "settings.production.asset_policy",
    )


def _load_section(root, section, validate):
    base = _read_document(root, f".studio/{section}.yaml")
    implicit_skills = set()
    if section == "team":
        from engine_skills import ROLE_SKILLS, local_role_skills
        for role, skills in ROLE_SKILLS.items():
            if isinstance(base.get(role), dict) and "skills" not in base[role]:
                base[role]["skills"] = list(skills)
                implicit_skills.add(role)
    validate(root, base)
    relative = f".studio/local/{section}.yaml"
    override = _read_document(root, relative, optional=True)
    merged = base
    if override is not None:
        merged = _merge(base, override, relative)
        try:
            validate(root, merged)
        except ConfigError as error:
            raise ConfigError(f"{relative}: {error}") from None
    if implicit_skills:
        home = Path.home()
        roots = {
            "claude": [Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude") / "skills"],
            "codex": [Path(os.environ.get("CODEX_HOME") or home / ".codex") / "skills", home / ".agents/skills"],
        }
        for provider, directories in roots.items():
            native = local_role_skills(directories)
            for role in implicit_skills:
                if merged[role]["provider"] == provider and "skills" not in (override or {}).get(role, {}):
                    merged[role]["skills"] = [*merged[role]["skills"], *native.get(role, ())]
    return merged


def load_config(root: Path) -> tuple[dict, dict]:
    """Return role records and settings after applying and validating optional overrides."""
    root = root.resolve()
    return _load_section(root, "team", _validate_team), _load_section(root, "settings", _validate_settings)


def _probe_env():
    return {**os.environ, "CI": "1", "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"}


def _run(command, root, input_text=None):
    if command[0] is None:
        return None
    try:
        return subprocess.run(
            command, cwd=root, stdin=subprocess.DEVNULL if input_text is None else None,
            input=input_text, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
            timeout=PROBE_TIMEOUT, env=_probe_env(), check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def _json(text):
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def _result_json(result):
    if result is None or result.returncode:
        return None
    return _json(result.stdout)


def _object(value):
    return value if isinstance(value, dict) else {}


def _array(value):
    return value if isinstance(value, list) else []


def orca_binary():
    # Bare "orca" on Linux can name the GNOME screen reader.
    command = os.environ.get("ORCA_CLI_COMMAND")
    if not command:
        if os.environ.get("ORCA_DEV_REPO_ROOT"):
            command = "orca-dev"
        else:
            command = "orca-ide" if sys.platform.startswith("linux") else "orca"
    return shutil.which(command)


def _orca(root):
    binary = orca_binary()
    version = _run([binary, "--version"], root)
    match = ORCA_VERSION.fullmatch(version.stdout.strip()) if version and not version.returncode else None
    status = _object(_result_json(_run([binary, "status", "--environment", "local", "--json"], root)))
    result = _object(status.get("result"))
    installed = _object(_result_json(_run([binary, "agent", "installed", "--environment", "local", "--json"], root)))
    agents = _array(_object(installed.get("result")).get("agents")) if installed.get("ok") is True else []
    identifiers = (_object(agent).get("id") for agent in agents)
    return {
        "installed": binary is not None,
        "version": match.group(1) if match else None,
        "reachable": status.get("ok") is True and _object(result.get("runtime")).get("reachable") is True,
        "agents": sorted({item for item in identifiers if isinstance(item, str) and item in PROVIDERS}),
    }


def _codex_auth(binary, root):
    if binary is None:
        return "unavailable"
    if any(key in os.environ for key in ("OPENAI_API_KEY", "CODEX_API_KEY")):
        return "api_key_environment"
    if os.environ.get("OPENAI_BASE_URL"):
        return "custom_endpoint_environment"
    result = _run([binary, "login", "status"], root)
    if result is None:
        return "unknown"
    # Some CLI versions write status to stderr.
    output = (result.stdout + "\n" + result.stderr).lower().splitlines()
    lines = {line.strip() for line in output}
    if result.returncode == 0:
        if "logged in using chatgpt" in lines:
            return "chatgpt"
        if any(line.startswith("logged in using an api key") for line in lines):
            return "api_key"
    if "not logged in" in lines:
        return "logged_out"
    return "unknown"


def _codex_models(rows, model_key, levels_key, effort_key):
    models = {}
    for raw in _array(rows):
        row = _object(raw)
        model = row.get(model_key)
        if not isinstance(model, str) or not CODEX_MODEL_ID.fullmatch(model):
            continue
        levels = [_object(level).get(effort_key) for level in _array(row.get(levels_key))]
        supported = [effort for effort in EFFORTS if effort in levels]
        if supported:
            models[model] = supported
    return dict(sorted(models.items()))


def _codex_app_models(binary, root):
    """Exchange only initialize and model/list over the local stdio transport."""
    if binary is None:
        return {}
    env = _probe_env()
    for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL"):
        env.pop(key, None)
    try:
        process = subprocess.Popen(
            [binary, "-c", 'model_provider="openai"', "app-server", "--listen", "stdio://"],
            cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", env=env,
        )
    except OSError:
        return {}

    def send(method, params=None, request_id=None):
        message = {"method": method}
        if params is not None:
            message["params"] = params
        if request_id is not None:
            message["id"] = request_id
        process.stdin.write(json.dumps(message) + "\n")
        process.stdin.flush()

    def receive(request_id):
        for line in process.stdout:
            response = _object(_json(line))
            if response.get("id") == request_id:
                return _object(response.get("result"))
        return {}

    completion = []

    def exchange():
        try:
            send("initialize", {
                "clientInfo": {"name": "studio-doctor", "version": "1.0"},
                "capabilities": {"explicitGatewayOauth": True},
            }, 1)
            if not receive(1):
                return
            send("initialized")
            rows = []
            cursor = None
            for request_id in range(2, 12):
                send("model/list", {"limit": 100, "cursor": cursor}, request_id)
                page = receive(request_id)
                if not isinstance(page.get("data"), list):
                    return
                rows.extend(_object(row) for row in page["data"])
                cursor = page.get("nextCursor")
                if cursor is None:
                    visible = [row for row in rows if row.get("hidden") is not True]
                    completion.append(_codex_models(visible, "model", "supportedReasoningEfforts", "reasoningEffort"))
                    return
                if not isinstance(cursor, str) or not cursor:
                    return
        except OSError:
            return
        finally:
            with suppress(OSError):
                process.stdin.close()
            process.stdout.close()

    # A read thread keeps the protocol portable on platforms that cannot select on pipes.
    worker = threading.Thread(target=exchange, daemon=True)
    worker.start()
    try:
        worker.join(PROBE_TIMEOUT)
    finally:
        if process.poll() is None:
            process.kill()
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            pass
    return completion[0] if not worker.is_alive() and completion else {}


def _codex_cache_models():
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    path = home / "models_cache.json"
    try:
        if not path.is_file() or path.stat().st_size > 8 * 1024 * 1024:
            return {}
        raw = _object(_json(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeError):
        return {}
    visible = [row for row in _array(raw.get("models")) if _object(row).get("visibility") == "list"]
    return _codex_models(visible, "slug", "supported_reasoning_levels", "effort")


def _codex_catalog(binary, root, auth):
    live = _codex_app_models(binary, root) if auth == "chatgpt" else {}
    if live:
        return "app-server", live
    cached = _codex_cache_models()
    return ("cache", cached) if cached else ("unavailable", {})


def _claude_models(binary, root):
    """Read only model selectors and supported efforts from a no-prompt SDK handshake."""
    request = {"type": "control_request", "request_id": "studio-catalog", "request": {"subtype": "initialize"}}
    result = _run(
        [binary, "-p", "--input-format", "stream-json", "--output-format", "stream-json",
         "--verbose", "--no-session-persistence", "--no-chrome", "--disable-slash-commands",
         "--strict-mcp-config", "--settings", '{"disableAllHooks":true}', "--tools", ""],
        root, input_text=json.dumps(request) + "\n",
    )
    if result is None or result.returncode:
        return {}
    for line in result.stdout.splitlines():
        message = _object(_json(line))
        reply = _object(message.get("response"))
        if (message.get("type") != "control_response" or reply.get("subtype") != "success"
                or reply.get("request_id") != request["request_id"]):
            continue
        models = {}
        for entry in _array(_object(reply.get("response")).get("models")):
            model = _object(entry)
            efforts = [e for e in CLAUDE_EFFORTS if e in _array(model.get("supportedEffortLevels"))]
            for name in (model.get("value"), model.get("resolvedModel")):
                if isinstance(name, str) and MODEL_ID.fullmatch(name):
                    models[name] = efforts
        return models
    return {}


def _claude_auth(binary, root):
    if binary is None:
        return "unavailable"
    if any(k in os.environ for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL")):
        return "api_or_custom_endpoint_environment"
    if any(os.environ.get(k, "").lower() in {"1", "true", "yes"} for k in
           ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY")):
        return "external_provider_environment"
    probe = _run([binary, "auth", "status", "--json"], root)
    data = _object(_result_json(probe))
    if data.get("loggedIn") is True:
        if (data.get("authMethod") == "claude.ai" and data.get("apiProvider") == "firstParty"
                and data.get("subscriptionType") in ("pro", "max", "team", "enterprise")):
            return "subscription"
        return "authenticated"
    return "logged_out" if data.get("loggedIn") is False else "unknown"


def _gh_auth(binary, root):
    if binary is None:
        return "unavailable"
    result = _run([binary, "auth", "status", "--no-refresh"], root)
    if result is None:
        return "unknown"
    return "authenticated" if result.returncode == 0 else "unauthenticated"


def doctor(root: Path) -> dict:
    """Return only statuses, program availability and public model identifiers."""
    binaries = {tool: shutil.which(tool) for tool in (
        "codex", "claude", "gh", "git", "python3", "rg", "node", "godot", "godot4", "blender",
    )}
    codex_auth = _codex_auth(binaries["codex"], root)
    source, models = _codex_catalog(binaries["codex"], root, codex_auth)
    claude_auth = _claude_auth(binaries["claude"], root)
    return {
        "orca": _orca(root),
        "codex": {
            "installed": binaries["codex"] is not None, "auth": codex_auth,
            "catalog_source": source, "models": models,
        },
        "claude": {
            "installed": binaries["claude"] is not None, "auth": claude_auth,
            "models": _claude_models(binaries["claude"], root) if claude_auth == "subscription" else {},
        },
        "gh": {"auth": _gh_auth(binaries["gh"], root)},
        "tools": {tool: path is not None for tool, path in binaries.items()},
    }


def validate_launch(root: Path, provider: str, model: str, effort: str | None) -> dict:
    """Raise ConfigError unless the provider, subscription and target can be verified."""
    _target(provider, model, effort, "launch")
    orca = _orca(root)
    if not orca["reachable"] or provider not in orca["agents"]:
        raise ConfigError("launch: Orca no está disponible con el agente solicitado instalado")
    if provider == "claude":
        binary = shutil.which("claude")
        auth = _claude_auth(binary, root)
        if auth != "subscription":
            raise ConfigError("launch: Claude Code requiere una suscripción activa de claude.ai de primera parte")
        source, models = "claude initialize", _claude_models(binary, root)
        if model not in models or (effort is not None and effort not in models[model]):
            raise ConfigError("launch: el par modelo/esfuerzo no se pudo verificar en el catálogo de Claude Code")
    else:
        binary = shutil.which("codex")
        auth = _codex_auth(binary, root)
        if auth != "chatgpt":
            raise ConfigError("launch: se requiere autenticación Codex por suscripción de ChatGPT")
        source, models = _codex_catalog(binary, root, auth)
        if effort not in models.get(model, []):
            raise ConfigError("launch: el par modelo/esfuerzo no se pudo verificar en el catálogo de Codex")
    return {"provider": provider, "model": model, "effort": effort, "auth": auth, "catalog_source": source}
