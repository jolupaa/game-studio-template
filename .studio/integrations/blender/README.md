# Blender

The adapter detects `.blend` files in the specified directory. If there are several, pass the path to the desired file with `--project`. When the classic file header is readable, the inventory shows the file format version. Use `--probe` to report the executable version. For an executable outside `PATH`, use `--executable` or `STUDIO_BLENDER_EXECUTABLE`.

| Operation | Options and verification |
| --- | --- |
| `open` | Launches Blender with the file open in the GUI and automatic execution of scripts embedded in the file disabled. |
| `test` | Runs the trusted validation script supplied via `--script` in background mode. A Python error produces a nonzero exit status. |
| `render` | Requires an output pattern via `--output`, for example `renders/test_####`. Use `--frame` to select the frame (default 1). Check the composition and the actual output path. |
| `import` | Requires a `.glb` or `.gltf` file via `--input` and a new `.blend` file via `--output`. The bundled script imports into an empty scene and saves the result. For other formats, use File → Import in the GUI. |

Capture stdout and stderr for tests, imports, and renders. Open the result and check scale, orientation, materials, and textures. A render provides visual evidence of the asset. Use the game engine to package the game.

```sh
python3 .studio/scripts/studio.py integrations command blender import --project /path/to/art --input props.glb --output props.blend --json
```

## Official references

[Blender command-line arguments](https://docs.blender.org/manual/en/4.5/advanced/command_line/arguments.html) · [Command-line rendering](https://docs.blender.org/manual/en/latest/advanced/command_line/render.html) · [glTF import operator](https://docs.blender.org/api/5.0/bpy.ops.import_scene.html#bpy.ops.import_scene.gltf) · [Saving from Python](https://docs.blender.org/api/current/bpy.ops.wm.html#bpy.ops.wm.save_as_mainfile)
