# Estudio de videojuegos en Orca

Una plantilla para dirigir proyectos de videojuegos desde un solo chat. El **Game Director & Executive Producer** acuerda el objetivo contigo y encarga diseño, programación, arte y QA a especialistas bajo demanda. Orca ejecuta el trabajo y guarda sus tareas, dependencias, mensajes y workers. Git conserva las entregas y la memoria de cada juego.

## Primer proyecto

Necesitas Git, Python 3.10 o posterior, la aplicación Orca con su CLI y una suscripción autenticada para los modelos efectivos. Usa `python3` o `py -3` si es el nombre del intérprete en tu equipo. El hook de `orca.yaml` usa `python`.

Desde el checkout de esta plantilla:

```sh
python .studio/scripts/studio.py setup
python .studio/scripts/studio.py validate --online
python .studio/scripts/studio.py init ../mi-juego
python .studio/scripts/studio.py init ../mi-juego --apply
```

Revisa y confirma la instalación desde el nuevo repositorio. Ábrelo como proyecto en Orca y ejecuta allí `python .studio/scripts/studio.py start`. Describe el juego al director. Si utilizaste **Use this template** en GitHub y ya estás en el clon de tu nuevo juego, usa `init . --apply` en él.

## Un proyecto existente o una actualización

Ejecuta desde la versión deseada de la plantilla:

```sh
python .studio/scripts/studio.py install ../juego-existente
python .studio/scripts/studio.py install ../juego-existente --apply
python .studio/scripts/studio.py update ../juego-existente
python .studio/scripts/studio.py update ../juego-existente --apply
```

Cada operación presenta un plan y comprueba conflictos. El manifiesto registra la versión instalada y los contenidos administrados. Las instrucciones y la configuración de Orca preexistentes pertenecen al proyecto. Revisa ambas al incorporar el estudio. [Instalación](docs/INSTALLATION.md) · [Actualización](docs/UPDATING.md)

## Equipo de fábrica

| Rol | Modelo preferido | Modelo efectivo por defecto |
|---|---|---|
| Dirección y producción | Codex · GPT-6.2 Astra | `gpt-6.2-astra`, high |
| Diseño | Antigravity · Claude Opus 5.5 | `gpt-6.2-astra`, medium |
| Dirección técnica y gameplay | Antigravity · Claude Sonnet 5.5 | `gpt-6.2-sol`, medium |
| Dirección artística y contenidos | Antigravity · Gemini 4 Carbon | `gpt-6.2-sol`, medium |
| QA y playtesting | Codex · GPT-6.2 Sol | `gpt-6.2-sol`, medium |

Los cinco valores efectivos de fábrica utilizan Codex. Comprueba el catálogo de tu cuenta con `doctor`. Para cambiar un modelo, modifica `.studio/local/team.yaml` y usa `validate --online`. Para una especialidad temporal, el director añade identidad, responsabilidad y condición de cierre a una tarea. Cada instancia cuenta dentro del máximo compartido de tres workers. [Personalización](docs/CUSTOMIZATION.md) · [Delegación](.studio/protocols/delegation.md)

## Estructura y operación

| Ruta | Propiedad y finalidad |
|---|---|
| `orca.yaml` | Configuración nativa de Orca para el setup y la pestaña inicial |
| `.studio/team.yaml`, `.studio/settings.yaml` | Configuración del estudio que interpreta la CLI Python |
| `.studio/agents/`, `.studio/protocols/` | Cinco instrucciones de rol y acuerdos de operación |
| `.studio/workflows/`, `.studio/templates/` | Fases de producción y formatos de entrega |
| `.studio/integrations/`, `.studio/scripts/`, `.studio/tests/` | Adaptadores, interfaz y pruebas |
| `docs/`, `VERSION`, `CHANGELOG.md`, `AGENTS.md` | Guías, historial y entrada para agentes |
| `studio-project/` | Memoria que se crea en cada videojuego |
| `.studio/local/`, `.studio/state/` | Preferencias y recuperación privadas del checkout |

`python .studio/scripts/studio.py --help` enumera las operaciones. `test` ejecuta las pruebas aisladas. `integrations detect` inventaría herramientas y marcadores de proyecto. `resume` recupera el Run del director y muestra el estado real de Orca y Git.

[Uso diario](docs/USAGE.md) · [Orquestación y recuperación](docs/ORCHESTRATION.md) · [Solución de problemas](docs/TROUBLESHOOTING.md) · [Verificación de la distribución](docs/VERIFICATION.md)

## Repositorio plantilla de GitHub

Una vez que el propietario disponga de un remoto con la versión revisada, puede activar **Settings → General → Template repository** con permisos de administración. Los repositorios generados tienen su propio historial de cambios. El comando `update` aplica versiones posteriores desde un checkout de la plantilla. [Documentación de GitHub](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-template-repository)
