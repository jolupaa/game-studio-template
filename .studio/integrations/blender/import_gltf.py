"""Punto de entrada de Blender para importar glTF a un archivo nuevo."""

from pathlib import Path
import sys

import bpy


def main():
    source, output = sys.argv[sys.argv.index("--") + 1:]
    if Path(output).exists():
        raise FileExistsError(output)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if "FINISHED" not in bpy.ops.import_scene.gltf(filepath=source):
        raise RuntimeError(f"Falló la importación de {source}")
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=output):
        raise RuntimeError(f"Falló el guardado de {output}")


if __name__ == "__main__":
    main()
