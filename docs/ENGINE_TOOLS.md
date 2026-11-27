# Engine MCP runtimes and editor bridges

Registering an MCP server in a client does not install the server or the editor side it talks to. `.studio/scripts/engine_packages.py` covers that second part. It needs Python 3.10 or later, [uv](https://docs.astral.sh/uv/) (`uvx`), and Node.js 18 or later (`npm`). The script prints its messages in Spanish.

## Preview and apply

For a complete studio installation, use `studio.py init`, `install`, or `update` from the template checkout. Each previews the project changes and adds the skills and client registrations alongside the runtime steps when you pass `--apply`. In a game checkout, `studio.py setup --preview` shows the setup plan and `studio.py setup` installs it. [Installation commands](INSTALLATION.md)

Run these from the game repository root.

```sh
python3 -B .studio/scripts/engine_packages.py plan --project .
python3 -B .studio/scripts/engine_packages.py apply --project .
python3 -B .studio/scripts/engine_packages.py apply --project . --blender-user-addon
```

`plan` is offline. It runs no processes, downloads nothing, and writes nothing. It lists the manifest changes, the commands that `apply` will run, and the state of each editor bridge.

`apply` writes the manifest changes, downloads the pinned packages into your uv and npm caches, and stages the Blender add-on. Only `--blender-user-addon` writes to your Blender user profile. Downloading executables needs the owner's approval under the [security protocol](../.studio/protocols/security.md), so review the preview first.

Running `apply` again is safe. If a step fails, the other steps still run, the command exits with status 1, and the message names the failed step and the command to retry. Manifest changes written before the failure stay in place. Check the cause (network, proxy, `PATH`) and run it again. Review manifest changes with `git diff` and commit them yourself.

Only engine markers in the project root are detected. For a nested engine project, pass its directory to `--project`.

## Pinned versions

| Component | Pin | Source |
|---|---|---|
| Blender MCP server and add-on | `mcp-for-blender@2.3.3`, MIT | [PyPI](https://pypi.org/project/mcp-for-blender/2.3.3/), [ahujasid/mcp-for-blender](https://github.com/ahujasid/mcp-for-blender) |
| Godot MCP server | `@coding-solo/godot-mcp@0.1.1`, MIT | [npm](https://www.npmjs.com/package/@coding-solo/godot-mcp/v/0.1.1), [Coding-Solo/godot-mcp](https://github.com/Coding-Solo/godot-mcp) |
| MCP for Unity bridge | commit `c14de1e6dc01ab42d2bb358730cff954bce0ce6b` (tag `v10.1.0`), MIT | [CoplayDev/unity-mcp](https://github.com/CoplayDev/unity-mcp/tree/v10.1.0/MCPForUnity) |
| MCP for Unity server | `mcpforunityserver==10.1.0`, MIT | [PyPI](https://pypi.org/project/mcpforunityserver/10.1.0/) |
| Unreal MCP | the `ModelContextProtocol` and `AllToolsets` plugins shipped with your engine | [Epic's Unreal Engine skills](https://github.com/EpicGames/unreal-engine-skills-for-claude-code-plugin) |

The script checks two downloads against recorded digests:

- The Blender add-on inside the package must have SHA-256 `8f94e20bce81ca83a0b422d931cc4271cc0740f60eeac6bc812ed2b85ce9dda4`. A different file is not staged.
- The Godot package recorded in the npm cache must have integrity `sha512-tSwmKN5D3JWGfnyPFxijxjdsT+GKIQrf9g6zYNefLvOVYx2UTC9PhyFFHc9vphtjyFrtjYf1n5Vq1zRNN3UXBA==`.

Transitive Python and npm dependencies are **not** locked. uv and npm resolve them when they fill the cache. The Python wheels are pinned by version only. The npm step runs with `--ignore-scripts`.

Clients must request the same versions to reuse the cache: `uvx mcp-for-blender@2.3.3` and `npx -y @coding-solo/godot-mcp@0.1.1`. Unity listens at `http://127.0.0.1:8080/mcp` and Unreal at `http://127.0.0.1:8000/mcp`. Project files contain no machine paths or credentials.

The processes started by this script receive `DISABLE_TELEMETRY=true`. That does not configure the MCP client or the editor. Set telemetry preferences there as well.

## Installed is not the same as active

| Status | Meaning |
|---|---|
| `ready` | The package is in the local cache. |
| `staged` | The add-on file is in the project state folder. Blender is unchanged. |
| `needs-activation` | The add-on was copied into your Blender profile but is not enabled. |
| `present` | An identical add-on file was already in the profile. It may still be disabled. |
| `conflict` | A different MCP add-on exists. Nothing was changed. |
| `pending-project-change` | A manifest change is planned but not written. |
| `needs-editor` | The project declares the bridge. Open or restart the editor and start its server. |
| `manual` | The script cannot do this safely. Follow the message. |
| `failed` | The step did not complete. |

None of these statuses proves that an editor is connected. Confirm with a read-only tool call from the client.

## Blender

`apply` stages the add-on at `.studio/state/engine-runtime/blender/blender_mcp.py`, which Git ignores. You then have two options:

- In Blender, open **Edit > Preferences > Add-ons**, install that file from disk, and enable **MCP for Blender**.
- Run `apply --blender-user-addon`. It copies the file to `scripts/addons/blender_mcp.py` in the newest Blender profile. Then enable the add-on in Preferences.

Either way, start the connection from the add-on's panel in the 3D View sidebar. Restart Blender if it was already open.

The opt-in copy never overwrites anything. An identical file counts as `present`. Any other MCP for Blender add-on in that profile, including an older official release or a local edit, is reported as `conflict`. To replace it, back it up and remove it yourself, then run the command again. Do not use `uvx mcp-for-blender install-addon` to keep a custom file: upstream replaces recognized installations (it keeps a `.bak` copy).

The newest profile is the highest version folder under `~/.config/blender` or its Flatpak equivalent on Linux, `~/Library/Application Support/Blender` on macOS, or `%APPDATA%\Blender Foundation\Blender` on Windows. Blender creates that folder after it has run once, and it does not carry add-ons from one version to the next. To choose a different add-ons directory, set `BLENDERMCP_ADDONS_DIR` (or `BLENDER_USER_ADDONS`).

## Godot

On 27 November 2026 the Godot project's repositories showed no Foundation-maintained MCP server, and Godot's Asset Library labeled its MCP submissions as community projects. The studio uses Coding-Solo's community server because it works locally with the standard Godot executable and supports project inspection and debugging without an editor extension or hosted account. Its Godot 4 skills come from the same game development collection used for the other engines, including GDScript, nodes and scenes, shaders, animation, and headless tests. [Godot project repositories](https://github.com/orgs/godotengine/repositories?q=mcp) · [Godot Asset Library listing](https://godotengine.org/asset-library/asset/5245) · [Server maintained by Coding-Solo](https://github.com/Coding-Solo/godot-mcp) · [Skill sources and licenses](../.studio/integrations/skill-packs/README.md)

`godot-mcp` runs the Godot executable and needs no editor plugin or project change. If it does not find Godot, set `GODOT_PATH` in the client's environment. `apply` always caches this package and the Blender package, whatever the project's engine.

For teams sharing a repository across operating systems, check the Godot command in both client configurations. On Linux and macOS it is `npx -y @coding-solo/godot-mcp@0.1.1`. On native Windows it is `cmd /c npx -y @coding-solo/godot-mcp@0.1.1`. The installer selects the host form when it creates a registration and preserves existing registrations.

## Unity

The bridge is added only when the directory has both `ProjectSettings/ProjectVersion.txt` and `Packages/manifest.json`, with Unity 2021.3 or later. `apply` adds this dependency and keeps the others:

```json
"com.coplaydev.unity-mcp": "https://github.com/CoplayDev/unity-mcp.git?path=/MCPForUnity#c14de1e6dc01ab42d2bb358730cff954bce0ce6b"
```

An existing `com.coplaydev.unity-mcp` entry is left as it is, even if it points to another version or a fork. Unity needs Git to resolve the package and updates `Packages/packages-lock.json` itself. Open the project, wait for the import, and start the HTTP server from **Window > MCP for Unity**. For Unity projects, `apply` also caches the matching server package.

## Unreal Engine

The `.uproject` is changed only when all of the following are true:

- The directory contains exactly one `.uproject`.
- The script finds the engine for its `EngineAssociation`.
- That engine contains both `ModelContextProtocol.uplugin` and `AllToolsets.uplugin`.

The engine is located through `UE_ENGINE_ROOT`, an `Engine/` folder in or beside the project (source builds), `Epic/UnrealEngine/Install.ini` on Linux and macOS, or the default Epic Games folder on Windows and macOS. Set `UE_ENGINE_ROOT` for custom locations. Otherwise the bridge is `manual`, and the same applies if the plugins are already enabled but the engine cannot be verified.

New plugin entries use `"TargetAllowList": ["Editor"]` to keep the agent plugins out of game builds. An existing entry keeps its settings, and `"Enabled": false` becomes `true`, as Epic's setup guide specifies. Check the preview if you disabled either plugin on purpose. `AllToolsets` exposes every toolset; enable individual toolset plugins by hand if you want a smaller set.

The MCP server does not start by default. After restarting the editor, run `ModelContextProtocol.StartServer` in its console, or launch it with `-ModelContextProtocolStartServer`. Auto-start is a per-user editor setting, which the script does not change. The script also does not install the optional proxy.

## Python interface

| Function | Behavior |
|---|---|
| `plan_packages(root)` | Returns `{relative path: new file bytes}` for the manifests that must change. Offline; writes nothing. Raises `ValueError` for a malformed manifest or one that links outside the project. |
| `preview_packages(root)` | Returns the JSON-compatible preview that `plan` prints. |
| `install_packages(root, blender_user_addon=False)` | Fills the caches, stages the add-on, and reports each item. Does not write project manifests. Raises `ProvisionError`, a `RuntimeError` with a `report` attribute, if any step fails. |

The caller writes the result of `plan_packages` before `install_packages` to get an accurate bridge status. The unit tests replace `uvx` and `npm` with local stand-ins and need no network:

```sh
python3 -B -m unittest discover -s .studio/tests -p test_engine_packages.py
```

## Verification record (2026-11-27, Linux)

Checked with temporary home folders, caches, and project copies:

- The default installer ran against the real registries for a Unity fixture and a copy of an Unreal 5.9 project, with `--blender-user-addon` pointed at a temporary add-ons folder. A second run reported the add-on as `present`.
- Blender 5.3.0 in background mode enabled the installed add-on (protocol 16) with temporary user folders.
- `uvx --offline` started the cached Blender package, and the cached Godot server answered an MCP `initialize` request offline.
- With a temporary official Godot 4.7.2 Linux binary, the installed Godot MCP advertised 14 tools. Calling `get_godot_version` returned `4.7.2.stable.official.ed1daf0bf`.
- The local Unreal 5.9.0 preview 2 installation contains both plugin descriptors under `Engine/Plugins/Experimental`, and the project copy received both entries.

Not verified: opening Unity or Unreal with the modified project, starting either HTTP server, a live Blender connection, Windows, and macOS. Unreal 5.9 marks these plugins experimental, so their names or behavior may change in a later engine version.
