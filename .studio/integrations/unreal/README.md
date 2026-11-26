# Unreal Engine

Detecta `*.uproject` y lee `EngineAssociation`. Puede ser un identificador de una instalación personalizada. La versión del motor se obtiene de `Engine/Build/Build.version` cuando está accesible. Usa `--project` con el descriptor exacto si hay varios. Indica `STUDIO_UNREAL_ROOT` para una instalación fuera de `PATH`, o `--executable` si ya conoces el binario.

| Operación | Opciones y evidencia |
| --- | --- |
| `open` | Abre el descriptor en la GUI. Comprueba el mapa de inicio y el registro del editor. |
| `compile` | Ejecutable planificado `Build.sh` o `Build.bat` de UnrealBuildTool. Pide `--target JuegoEditor` y `--platform Linux\|Win64\|Mac`. `--configuration` por defecto es `Development`. Requiere el SDK y compilador adecuados. |
| `test` | Pide `--filter` con nombre o prefijo de Automation. Acepta `--output` para el directorio del informe. Usa NullRHI. Para pruebas gráficas usa Automation en la GUI o la configuración de CI del proyecto. Comprueba casos ejecutados y sus resultados. |
| `build` | Prepara `RunUAT BuildCookRun` para compilar, cocinar, preparar, empaquetar y archivar. Pide `--platform` y `--output` para el directorio de archivo. Revisa los mapas configurados y la ruta del log que imprime UAT. |
| `import` | Pide `--script` de confianza, con Python Editor Script Plugin habilitado. Usa un script con tareas de importación de `AssetTools` y guardado explícito. Comprueba destino, cambios y log. En GUI usa el Content Browser. |

El inventario señala `Saved/Logs` del proyecto. Para el editor y UBT puedes indicar `--log` con una ruta absoluta o relativa a la raíz del proyecto. En Windows, los planes de compilación y build apuntan a scripts `.bat` de Epic. Ejecútalos manualmente desde el entorno de desarrollo correspondiente con rutas revisadas. En Unix, la instalación debe incluir los scripts del motor.

```sh
python3 .studio/scripts/studio.py integrations command unreal build --project /ruta/Juego.uproject --platform Linux --output builds/linux --json
```

Fuentes oficiales. [Argumentos del editor](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-command-line-arguments-reference) · [UnrealBuildTool](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-build-tool-in-unreal-engine) · [Pruebas de Automation](https://dev.epicgames.com/documentation/en-us/unreal-engine/run-automation-tests-in-unreal-engine) · [Build y empaquetado](https://dev.epicgames.com/documentation/en-us/unreal-engine/build-operations-cooking-packaging-deploying-and-running-projects-in-unreal-engine) · [Python del editor](https://dev.epicgames.com/documentation/en-us/unreal-engine/scripting-the-unreal-editor-using-python) · [AssetTools](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/AssetTools)
