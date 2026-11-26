# Git y concurrencia

El director parte del commit integrado de la rama autorizada. Cada worker recibe un worktree aislado creado por Orca y un conjunto finito de rutas de escritura. Mantén sin solapamiento las rutas activas, incluidos directorios y archivos auxiliares. Escenas, prefabs, mapas, Blueprints, modelos Blender y ajustes globales tienen un único propietario a la vez. Acuerda LFS y los patrones en `.gitattributes` al introducir binarios grandes, confirma que todos los colaboradores tienen LFS disponible y prueba el checkout antes de migrar archivos existentes.

Un commit por entrega coherente, con asunto imperativo y alcance identificable. El handoff incluye hash, archivos, verificación y limitaciones. El director usa `git show --stat`, `git diff <base>...<entrega>`, `git status` y, ante cambios superpuestos, revisa el contenido con los autores. Verifica que la entrega deriva de la base acordada y aplica el commit en la rama de integración autorizada con el worktree limpio. Ejecuta las pruebas sobre el resultado integrado. Actualiza el estado del proyecto con la revisión y el commit final.

Conserva cambios ajenos, binarios de origen y ramas pendientes. Nunca ejecutes reset destructivo, force push ni elimines un worktree con cambios o commits pendientes. Liberar un worker cierra su recurso de ejecución; el worktree y los commits se inspeccionan por separado.
