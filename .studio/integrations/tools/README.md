# Herramientas e integraciones

Desde la raíz del repositorio, usa Python 3.10 o posterior.

```sh
python3 .studio/scripts/studio.py integrations detect --project /ruta/juego --json
python3 .studio/scripts/studio.py integrations detect ffprobe --probe --json
python3 .studio/scripts/studio.py integrations command ffprobe inspect --input audio/muestra.wav --json
```

`detect` inventaría la ruta indicada y sus marcadores inmediatos. Si el juego está en un subdirectorio, indica ese directorio o el archivo descriptor. En cada fila muestra disponibilidad, ruta del ejecutable, versión de instalación cuando se conoce, marcadores de proyecto y acciones. `--probe` ejecuta únicamente el argumento de versión en un proceso directo con límite de cinco segundos. Usa el inventario sin `--probe` para evitar lanzar binarios. Para un adaptador con binario, `--executable` prevalece sobre `STUDIO_<ID>_EXECUTABLE` y sobre el descubrimiento automático.

`command` devuelve `argv` y `cwd`. Las rutas de opciones se resuelven respecto a `cwd`, salvo `--project` y `--executable`, que se resuelven desde el directorio de invocación. Cada argumento conserva su valor por separado. En una automatización autorizada pasa la lista a un proceso directo con `shell=False` y comprueba estado, stdout, stderr y artefactos. Los scripts `.bat` de Unreal requieren el entorno de desarrollo de Windows y ejecución manual según su [guía](../unreal/README.md). La disponibilidad del binario no comprueba licencia, SDK, módulos ni que el proyecto esté sano.

## Motores y 3D

[Unity](../unity/README.md) · [Unreal](../unreal/README.md) · [Godot](../godot/README.md) · [Blender](../blender/README.md)

## Imágenes, audio y builds nativos

| Adaptador | Operaciones |
| --- | --- |
| `magick` | `inspect --input imagen.png` llama a `magick identify`. `convert --input origen.png --output destino.webp` usa ImageMagick 7. Comprueba dimensiones, perfil y alfa. |
| `ffprobe` | `inspect --input clip.wav` emite metadatos JSON de audio o vídeo. Comprueba duración, códec y canales según el asset. |
| `ffmpeg` | `convert --input origen.wav --output destino.ogg` convierte según el formato de salida y evita sobrescribir. Escucha el resultado y comprueba sus propiedades con ffprobe. |
| `cmake` | Detecta `CMakeLists.txt`. `configure --output build`, `build --output build` y `open --output build` usan el mismo directorio. La apertura en IDE depende del generador. |
| `ctest` | `test --output build --log ctest.log` usa el árbol configurado por CMake. Comprueba que se detectaron casos y conserva el informe de fallos. |

Para edición interactiva, el editor del motor cubre la inspección en contexto, Blender la geometría y el render, y Audacity la escucha y edición de audio. Conserva el fichero fuente y documenta el formato de importación o exportación. [Manual de Audacity](https://manual.audacityteam.org/man/file_menu.html)

Fuentes oficiales. [ImageMagick identify](https://imagemagick.org/identify/) · [CLI de ImageMagick](https://imagemagick.org/command-line-processing/) · [FFmpeg](https://ffmpeg.org/ffmpeg.html) · [FFprobe](https://ffmpeg.org/ffprobe.html) · [CMake](https://cmake.org/cmake/help/latest/manual/cmake.1.html) · [CTest](https://cmake.org/cmake/help/latest/manual/ctest.1.html)

## MCP

`detect mcp` identifica `.mcp.json` en la ruta dada y lista las claves de `mcpServers`. La presencia del archivo solo indica configuración local. El cliente autorizado inicializa la sesión, negocia la versión y enumera `tools/list` si el servidor ofrece herramientas. Usa la documentación del servidor y las capacidades de la sesión para verificar edición, importación, compilación y pruebas. Conserva en `studio-project/` el nombre de la herramienta y su resultado. Evita volcar valores de entorno, cabeceras y tokens.

Fuentes originales. [Formato de proyecto de Claude Code](https://code.claude.com/docs/en/mcp) · [Ciclo de sesión MCP](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle) · [Herramientas MCP](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)

## Ampliar el inventario

Añade un `Adapter` a `ADAPTERS` en `integrations.py` con binarios, argumento de versión y acciones. Si reconoce proyectos, añade el marcador y la extracción de versión a `find_projects`. Implementa el plan como lista de argumentos y documenta la operación y sus requisitos con la fuente primaria. Añade un caso aislado en `test_integrations.py` con archivos temporales y sin ejecutar el plan.
