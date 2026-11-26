# Godot 4

Detecta `project.godot`. Si `config/features` empieza con una versión, el inventario la muestra como indicio de la serie mayor y menor. Consulta la versión del ejecutable con `--probe`. Elige el editor .NET con `--executable` o `STUDIO_GODOT_EXECUTABLE` si el proyecto lo requiere.

| Operación | Opciones y evidencia |
| --- | --- |
| `open` | Abre el proyecto con `--editor`. Verifica el árbol de escena y el panel de salida. |
| `compile` | Pide `--script` de GDScript y prepara `--check-only`. Es una comprobación de análisis de ese script. |
| `test` | Pide `--script` con el runner headless del proyecto. El runner debe terminar y propagar su estado. Revisa log y recuento de casos. |
| `import` | Prepara `--headless --import` para que el editor procese los recursos ya copiados al proyecto. Comprueba errores y archivos generados. |
| `build` | Pide `--preset` de `export_presets.cfg` y `--output` con nombre de fichero. Requiere un binario editor, plantillas de exportación compatibles y el directorio de destino. |

`--log` se convierte en `--log-file`. Para C# usa la compilación del editor .NET o el proyecto del SDK que ya mantiene el equipo. Los plugins de test pueden requerir sus propios argumentos.

```sh
python3 .studio/scripts/studio.py integrations command godot build --project /ruta/juego --preset 'Linux Demo' --output builds/juego.x86_64 --log godot.log --json
```

Fuentes oficiales. [CLI de Godot](https://docs.godotengine.org/en/stable/tutorials/editor/command_line_tutorial.html) · [Exportación de proyectos](https://docs.godotengine.org/en/stable/tutorials/export/exporting_projects.html) · [Conceptos básicos de C#](https://docs.godotengine.org/en/stable/tutorials/scripting/c_sharp/c_sharp_basics.html)
