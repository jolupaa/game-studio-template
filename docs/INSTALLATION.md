# Instalación de la plantilla

Necesitas Python 3.10 o posterior, Git y un checkout de confianza de la plantilla con la versión deseada en `HEAD`. Ejecuta allí los comandos siguientes. Usa la raíz del juego como destino.

Cada comando muestra una vista previa. Repite el comando con `--apply` para aplicar el plan al árbol de trabajo. Si aparecen conflictos, el comando devuelve un código distinto de cero.

## Crear un repositorio para un juego nuevo

```sh
python3 -B .studio/scripts/studio.py init "/ruta/mi juego"
python3 -B .studio/scripts/studio.py init "/ruta/mi juego" --apply
```

El comando crea el destino si hace falta e inicializa Git si el directorio carece de repositorio. Puedes omitir el destino cuando ya estás en el directorio del juego y ejecutas `studio.py` por su ruta absoluta desde la plantilla.

Si vas a convertir en juego un clon de la plantilla, entra en ese clon y usa el destino explícito:

```sh
python3 -B .studio/scripts/studio.py init .
python3 -B .studio/scripts/studio.py init . --apply
```

## Incorporar el estudio a un juego existente

```sh
python3 -B .studio/scripts/studio.py install "/ruta/mi juego"
python3 -B .studio/scripts/studio.py install "/ruta/mi juego" --apply
```

`install` requiere la raíz de un repositorio Git existente. Busca marcadores de Godot, Unity y Unreal Engine en la raíz y en los archivos del índice. Si encuentra varios motores o carece de indicios suficientes, deja el motor por confirmar en el estado inicial.

La instalación conserva `README.md`, `AGENTS.md`, `orca.yaml`, `VERSION` y `CHANGELOG.md` cuando ya pertenecen al proyecto. Si hace falta, añade al final de `.gitignore` las reglas para `.studio/local/` y `.studio/state/`, preservando su contenido anterior. Si Git ya tiene archivos de esos directorios en el índice, revisa su contenido y retíralos del índice antes de instalar. Si una regla de `.studio/.gitignore` anula la exclusión, corrígela antes de volver a aplicar.

La memoria inicial se guarda en `studio-project/brief.md` y `studio-project/status.md`. Los archivos de memoria existentes se conservan. El manifiesto `.studio/managed.json` registra la versión de la plantilla y los SHA-256 de los archivos gestionados. Git debe versionar la memoria compartida, el manifiesto y los archivos del estudio. Revisa `git status` desde el juego y registra la instalación en un commit propio.

Si ya existe un manifiesto válido, repetir `init` o `install` deja los archivos tal como están. Para incorporar otra versión, sigue la [guía de actualización](UPDATING.md).
