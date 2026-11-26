# Blender

Detecta archivos `.blend` del directorio indicado. Para seleccionar uno de varios, pasa su ruta a `--project`. Cuando la cabecera clásica es legible, muestra la versión de formato del archivo. La opción `--probe` informa de la versión del binario. Indica `--executable` o `STUDIO_BLENDER_EXECUTABLE` para un binario externo a `PATH`.

| Operación | Opciones y evidencia |
| --- | --- |
| `open` | Inicia Blender con el archivo en la GUI y autoejecución de scripts de archivo desactivada. |
| `test` | Ejecuta en segundo plano el script de validación de confianza indicado en `--script`. Un error de Python produce estado distinto de cero. |
| `render` | Pide `--output` como patrón de salida, por ejemplo `renders/prueba_####`. Usa `--frame` para el fotograma, con 1 por defecto. Revisa composición y ruta real generada. |
| `import` | Pide `--input` con `.glb` o `.gltf` y `--output` con un nuevo `.blend`. El script incluido importa en una escena vacía y guarda el resultado. Para otros formatos usa File → Import en la GUI. |

Captura stdout y stderr para pruebas, importaciones y renders. Abre el resultado y comprueba escala, orientación, materiales y texturas. Un render es evidencia visual del asset. El empaquetado del juego corresponde al motor.

```sh
python3 .studio/scripts/studio.py integrations command blender import --project /ruta/arte --input props.glb --output props.blend --json
```

Fuentes oficiales. [Argumentos de Blender](https://docs.blender.org/manual/en/4.5/advanced/command_line/arguments.html) · [Render desde la CLI](https://docs.blender.org/manual/en/latest/advanced/command_line/render.html) · [Operador glTF](https://docs.blender.org/api/5.0/bpy.ops.import_scene.html#bpy.ops.import_scene.gltf) · [Guardado desde Python](https://docs.blender.org/api/current/bpy.ops.wm.html#bpy.ops.wm.save_as_mainfile)
