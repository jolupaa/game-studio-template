# Tools and integrations

From the repository root, use Python 3.10 or later.

```sh
python3 .studio/scripts/studio.py integrations detect --project /ruta/juego --json
python3 .studio/scripts/studio.py integrations detect ffprobe --probe --json
python3 .studio/scripts/studio.py integrations command ffprobe inspect --input audio/muestra.wav --json
```

`detect` inventories the specified path and the project markers directly within it. If the game lives in a subdirectory, pass that directory or the project descriptor. Each row shows availability, executable path, installed version when known, project markers, and actions. `--probe` launches a direct process with only the version argument and a five-second timeout. Run the inventory without `--probe` to skip launching executables. For an adapter with an executable, `--executable` takes precedence over `STUDIO_<ID>_EXECUTABLE` and automatic discovery.

`command` returns `argv` and `cwd`. Paths passed as options are resolved relative to `cwd`. The exceptions are `--project` and `--executable`, which are resolved relative to the invocation directory. Each argument is retained as a separate value. In authorized automation, pass the argument list directly to the process with `shell=False` and check the exit status, stdout, stderr, and artifacts. Unreal's `.bat` scripts require the Windows development environment and must be run manually as described in the guide. Check licensing, SDKs, modules, and project health separately from executable availability. [Unreal integration guide](../unreal/README.md)

## Game engines and 3D

[Unity](../unity/README.md) · [Unreal](../unreal/README.md) · [Godot](../godot/README.md) · [Blender](../blender/README.md)

## Images, audio, and native builds

| Adapter | Operations |
| --- | --- |
| `magick` | `inspect --input imagen.png` calls `magick identify`. `convert --input origen.png --output destino.webp` uses ImageMagick 7. Check dimensions, color profile, and alpha. |
| `ffprobe` | `inspect --input clip.wav` emits JSON metadata for audio or video. Check duration, codec, and channels as applicable to the asset. |
| `ffmpeg` | `convert --input origen.wav --output destino.ogg` converts to the output format and avoids overwriting files. Listen to the result and check its properties with ffprobe. |
| `cmake` | Detects `CMakeLists.txt`. `configure --output build`, `build --output build`, and `open --output build` use the same directory. Opening the build in an IDE depends on the generator. |
| `ctest` | `test --output build --log ctest.log` uses the build tree configured by CMake. Verify that it discovered test cases and retain the failure report. |

For interactive work, use the game engine editor to inspect assets in context, Blender for geometry and rendering, and Audacity to listen to and edit audio. Keep the source file and document the import or export format. [Audacity manual](https://manual.audacityteam.org/man/file_menu.html)

Official references

[ImageMagick identify](https://imagemagick.org/identify/) · [ImageMagick command-line interface](https://imagemagick.org/command-line-processing/) · [FFmpeg](https://ffmpeg.org/ffmpeg.html) · [FFprobe](https://ffmpeg.org/ffprobe.html) · [CMake](https://cmake.org/cmake/help/latest/manual/cmake.1.html) · [CTest](https://cmake.org/cmake/help/latest/manual/ctest.1.html)

## MCP

`detect mcp` finds `.mcp.json` at the given path and lists the keys under `mcpServers`. The file indicates local configuration only. The authorized client initializes the session, negotiates the protocol version, and uses `tools/list` to enumerate tools if the server provides them. Use the server documentation and session capabilities to verify editing, imports, compilation, and tests. Record the tool name and its result in `studio-project/`. Omit environment values, headers, and tokens from recorded output.

Primary references

[Claude Code project configuration](https://code.claude.com/docs/en/mcp) · [MCP session lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle) · [MCP tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)

## Extend the inventory

Add an `Adapter` to `ADAPTERS` in `integrations.py` with the executables, version argument, and supported actions. If the adapter recognizes projects, add the marker and version extraction to `find_projects`. Implement the command plan as an argument list and document the operation and its requirements using the primary source. In `test_integrations.py`, add an isolated test case that uses temporary files and verifies the plan without executing it.
