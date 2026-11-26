# Personalizar el estudio

Los valores de fábrica viven en `.studio/team.yaml` y `.studio/settings.yaml`. Usa `.studio/local/team.yaml` y `.studio/local/settings.yaml` para preferencias de esta máquina. Los cuatro archivos usan UTF-8 y YAML 1.2 en sintaxis JSON estricta. Usa comillas dobles en las claves y cadenas, y evita comentarios, comas finales y claves duplicadas. El cargador fusiona objetos por clave y reemplaza las listas completas.

## Equipo

| Rol | Nombre de misión | Proveedor y modelo efectivos | Esfuerzo | Preferencia |
| --- | --- | --- | --- | --- |
| `director` | Game Director & Executive Producer | `codex/gpt-6.2-astra` | `high` | Codex GPT-6.2 Astra |
| `designer` | Game Designer | `codex/gpt-6.2-astra` | `medium` | Antigravity Claude Opus 5.5 |
| `developer` | Technical Director & Gameplay Developer | `codex/gpt-6.2-sol` | `medium` | Antigravity Claude Sonnet 5.5 |
| `artist` | Art & Content Director | `codex/gpt-6.2-sol` | `medium` | Antigravity Gemini 4 Carbon |
| `qa` | QA Engineer & Playtester | `codex/gpt-6.2-sol` | `medium` | Codex GPT-6.2 Sol |

Cada rol conserva su nombre y su archivo de instrucciones `.studio/agents/{role}.md`. Dirección ocupa una instancia de coordinación. Los otros roles se activan bajo demanda y cada uno puede tener de una a tres instancias, sujetas al máximo compartido de tres workers adicionales. El registro de cada rol declara responsabilidades, permisos, herramientas y restricciones. Estas declaraciones guían al coordinador. Los permisos efectivos de ejecución se aplican también en Orca y el proveedor.

`provider`, `model` y `effort` son los tres valores efectivos. `preferred.label` es el nombre visible de la preferencia. `fallback` registra el respaldo de Codex para los roles con preferencia por Antigravity. El cambio de proveedor se hace editando los valores efectivos y pasa por la validación previa al lanzamiento.

Por ejemplo, guarda estos valores en `.studio/local/team.yaml` para subir el esfuerzo del rol de desarrollo.

```json
{
  "developer": {"effort": "high"}
}
```

## Antigravity

Consulta `orca agent installed --json` y `agy models` en la máquina que ejecutará el worker. Usa el ID exacto que devuelve `agy models`. El siguiente ejemplo configura al rol de arte para un modelo cuyo ID apareció en el catálogo local durante la verificación. Comprueba que esté disponible en tu catálogo antes de usarlo.

```json
{
  "artist": {
    "provider": "antigravity",
    "model": "gemini-4-hydrogen-medium",
    "effort": null
  }
}
```

`null` deja que el modelo use su esfuerzo predeterminado. Un esfuerzo explícito requiere que `agy --help` lo anuncie como una opción válida. El catálogo puede cambiar según la cuenta o la instalación.

Confirma que Antigravity usa una suscripción autorizada y que el modelo seleccionado está cubierto sin coste adicional. Registra esa confirmación en `.studio/local/settings.yaml`.

```json
{
  "approval": {"antigravity_subscription_attested": true}
}
```

La atestación es local y manual porque la CLI de Antigravity examinada no expone un estado de facturación. Revócala al cambiar de cuenta o si ya no puedes confirmar la cobertura. Codex requiere que `codex login status` indique autenticación de ChatGPT. Las variables de entorno para claves de API o endpoints alternativos desactivan esa comprobación positiva.

## Ajustes

- `max_workers` permite de uno a tres workers, además de dirección. `max_retries` es el número de reintentos tras el intento inicial. `retry_backoff_seconds` expresa la espera en segundos y `task_timeout_minutes` el plazo en minutos.
- `git.worker_commits` autoriza commits locales de workers con el permiso de rol correspondiente. `review` configura la revisión de dirección y el paso de QA antes de un lanzamiento.
- `integrations.orca` e `integrations.github` expresan las integraciones habilitadas. Las acciones externas y destructivas siguen requiriendo aprobación. `git.auto_push`, el permiso de publicación de cada rol y el coste adicional quedan deshabilitados por política.
- `memory.enabled` activa la memoria local. `memory.scope` admite `studio` y `project`. `autonomy` admite `supervised` y `delegated`, con supervisión como valor inicial.
- `production.engine` admite el nombre del motor o `null` cuando sigue pendiente. `production.target_platforms` contiene las plataformas preferidas y empieza vacía. `production.asset_policy` admite `original_only` y `original_or_licensed`. Estas preferencias informan el brief de producción.
- `state_dir` apunta a `.studio/state` y `project_dir` a `studio-project`. Son rutas relativas fijadas por la plantilla. La configuración, sus instrucciones y estas rutas deben quedar dentro de la raíz y sin enlaces simbólicos.

## Interfaz Python

El módulo `.studio/scripts/configuration.py` usa la biblioteca estándar de Python 3.10 o posterior.

- `load_config(root: Path) -> tuple[dict, dict]` valida los archivos de fábrica y aplica las preferencias locales. Devuelve `(team, settings)` con `team` indexado por rol. `instructions` es una ruta relativa a `root`. Un fallo de esquema, política o ruta produce `ConfigError`, subclase de `ValueError`. La carga funciona sin acceso a los proveedores.
- `doctor(root: Path) -> dict` devuelve un informe serializable en JSON. Incluye versión, alcance y agentes instalados en Orca, estado de autenticación de Codex, Claude y GitHub, los catálogos disponibles de Codex y Antigravity, y la presencia de herramientas. Consulta `model/list` por stdio si Codex está autenticado mediante ChatGPT y recurre a los IDs y esfuerzos visibles de `models_cache.json` si el servidor local no devuelve catálogo. Las consultas tienen tiempo límite y el informe solo contiene datos seleccionados, sin credenciales, rutas de cuenta ni salida cruda.
- `validate_launch(root: Path, provider: str, model: str, effort: str | None) -> dict` verifica Orca, el agente, el catálogo y la autenticación o atestación correspondiente. Devuelve `provider`, `model`, `effort`, `auth` y `catalog_source`, o lanza `ConfigError`. El coordinador puede usar ese resultado antes de construir los argumentos de Orca y omitir `--effort` cuando el valor sea `None`. La comprobación realiza consultas de estado y catálogo sin generar contenido.

Pruebas aisladas desde la raíz del repositorio.

```sh
python -B -m unittest discover -s .studio/tests -p test_configuration.py
```
