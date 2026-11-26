# Actualización del estudio

Usa un checkout de confianza de la plantilla con la versión deseada en `HEAD`. Ejecuta el comando desde ese checkout, con la raíz Git del juego como destino.

```sh
python3 -B .studio/scripts/studio.py update "/ruta/mi juego"
python3 -B .studio/scripts/studio.py update "/ruta/mi juego" --apply
```

El comando lee la distribución del commit de `HEAD`. Incluye los archivos raíz definidos por la plantilla y los archivos permitidos de `.studio/` y `docs/`. El estado local, las cachés y las ediciones sin commit quedan fuera. El archivo `VERSION` de la fuente usa el formato numérico `X.Y.Z`. El actualizador rechaza una versión inferior a la registrada en el manifiesto.

## Archivos gestionados y conflictos

El actualizador compara los SHA-256 del manifiesto del juego con los archivos actuales y con la versión entrante. Actualiza o retira un archivo cuando su contenido aún coincide con la versión instalada. Si la plantilla mantuvo el archivo, conserva también los cambios locales. Puede aceptar un archivo que ya coincide con la versión entrante.

`studio-project/`, el estado local y los archivos raíz del juego se conservan. `.gitignore` puede recibir las reglas de exclusión del estado local. La versión instalada se consulta en `.studio/managed.json`. El `VERSION` de la raíz puede pertenecer al propio juego.

Cuando ambas partes cambian un archivo gestionado de forma incompatible, el comando muestra el conflicto y se detiene antes de aplicar el plan. Guarda la personalización fuera de la ruta en conflicto. Para un archivo que sigue en la plantilla, deja en esa ruta la versión base o la versión entrante exacta. Si la plantilla retira el archivo, conserva tu copia con otro nombre y deja la ruta anterior vacía. Después, repite la vista previa y la aplicación. Reincorpora las personalizaciones que correspondan y revisa `git diff` y `git status` antes de hacer el commit.

## Recuperar una operación interrumpida

La aplicación escribe cada archivo mediante reemplazo y registra el manifiesto al final. Ante un error de escritura, intenta restaurar los archivos ya modificados. Una terminación abrupta, como un corte de energía, puede dejar cambios parciales y el directorio `.studio/lifecycle-pending`. El comando bloquea nuevas operaciones mientras exista ese directorio.

Confirma que el proceso anterior terminó. Guarda una copia del árbol de trabajo, revisa `git status` y restaura los archivos afectados y el manifiesto al estado previo desde tu commit o copia. Retira el directorio `.studio/lifecycle-pending` después de restaurar el estado y vuelve a ejecutar la vista previa. La recuperación de una terminación abrupta es manual.
