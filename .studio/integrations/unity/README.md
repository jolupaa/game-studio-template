# Unity

Detecta `ProjectSettings/ProjectVersion.txt`. El inventario muestra `m_EditorVersion` por separado de la versión del editor. Busca la versión fijada en las rutas habituales de Unity Hub. Si el proyecto carece de versión, prioriza el editor más reciente de Hub. Como alternativa, busca `Unity` o `Unity.exe` en `PATH`. Una instalación personalizada puede indicarse con `--executable` o `STUDIO_UNITY_EXECUTABLE`. Antes de abrir o comprobar un proyecto, verifica que las versiones coincidan y que el editor tenga licencia y módulos de plataforma.

| Operación | Opciones y evidencia |
| --- | --- |
| `open` | Abre la GUI con `-projectPath`. Revisa consola y escena inicial. |
| `compile` | Abre en modo batch y sale tras el inicio y la actualización de scripts activos. Puede poblar `Library/`. Comprueba el código de salida y el log de compilación. |
| `test` | Usa Unity Test Framework. Pide `--output resultados.xml` y acepta `--platform EditMode` o `PlayMode`. Revisa el XML y el recuento de casos ejecutados. Usa el editor para suites que necesiten gráficos. |
| `build` | Pide `--platform linux64\|win64\|macos` y `--output` con el ejecutable o bundle. Usa las escenas habilitadas y los módulos de build del proyecto. Para perfiles o plataformas adicionales aplica el método de build definido por el proyecto. |
| `import` | Sin opciones, deja que Unity procese los archivos de `Assets/` al arrancar en batch. Usa `--input` para un `.unitypackage` revisado. Comprueba archivos y metadatos importados. |

Los comandos batch escriben a la salida estándar con `-logFile -`. Pasa `--log` para elegir un archivo. El inventario muestra la ubicación habitual de `Editor.log`. Ejecuta una sola instancia por proyecto.

```sh
python3 .studio/scripts/studio.py integrations command unity test --project /ruta/juego --platform EditMode --output resultados.xml --log unity.log --json
```

Fuentes oficiales. [Instalación de Hub](https://docs.unity3d.com/es/2020.2/Manual/GettingStartedInstallingHub.html) · [Argumentos del editor](https://docs.unity3d.com/6000.0/Documentation/Manual/EditorCommandLineArguments.html) · [Unity Test Framework](https://docs.unity3d.com/Packages/com.unity.test-framework@1.4/manual/reference-command-line.html) · [Build de jugador](https://docs.unity3d.com/6000.0/Documentation/Manual/build-command-line.html) · [Logs](https://docs.unity3d.com/es/current/Manual/LogFiles.html)
