# Diagnóstico

| Síntoma | Comprobación y recuperación |
|---|---|
| Orca no responde | Abre la aplicación local. Compara `orca --version` con `orca status --environment local --json`. Usa el ejecutable de la instalación activa. |
| Workspace desconocido | Abre la raíz Git en Orca. Comprueba `orca worktree current --json` desde ese checkout. Para el director usa el workspace principal acordado. |
| Hook de setup fallido | Ejecuta `python --version` y `python .studio/scripts/studio.py validate` en el mismo shell. Revisa hooks previos del proyecto y el intérprete que usa el host. |
| Proveedor o modelo rechazado | Consulta `doctor`, `orca agent installed --environment local --json` y, si existe, `agy models`. Configura un ID de tu cuenta y ejecuta `validate --online`. |
| El worker solicita permisos | Inspecciona la acción y el alcance. El director solicita al propietario únicamente la aprobación pertinente. Mantén abierto el bloqueo si faltan permisos. |
| Dependencia o ruta ocupada | Revisa el grafo y las reservas. Espera el resultado del productor, verifica su diff e integra su commit antes de lanzar al consumidor. |
| Se perdió un recibo | Consulta Run, Task y Dispatch reales y los IDs de petición devueltos. Reanuda el Run antes de decidir un reintento. |
| El worker se desconectó | Inspecciona `worker-show`, el worktree y el último commit. Una liveness indeterminada requiere reconciliación antes de reemplazarlo. |
| Hay un conflicto de actualización | Conserva las versiones del proyecto y la plantilla. Revisa la vista previa y resuelve deliberadamente los archivos afectados según [actualización](UPDATING.md). |
| Falta un motor o hay otra versión | Usa `integrations --help`; comprueba el ejecutable y la versión del proyecto. Las pruebas de motores requieren las herramientas y licencias de ese host. |

Ante un fallo de esquema, ejecuta primero `validate` y compara las personalizaciones con el ejemplo documentado. Git conserva la infraestructura y la memoria del proyecto. El estado de ejecución pertenece a la instancia de Orca y a los archivos locales ignorados. Una copia de Git por sí sola no recupera procesos activos.
