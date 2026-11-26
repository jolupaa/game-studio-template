# Operar desde el director

Requiere un proyecto inicializado, abierto en Orca, con los archivos que se delegarán confirmados en Git. Ejecuta la CLI de ese checkout. Los ejemplos usan IDs devueltos por tu propia sesión.

```sh
python .studio/scripts/studio.py run "Validar el contrato de una entrega"
python .studio/scripts/studio.py task .studio/local/contrato.json
python .studio/scripts/studio.py dispatch TASK_ID
python .studio/scripts/studio.py status
```

Ejemplo mínimo de contrato para `task`. Un director puede generar estos archivos automáticamente. La ruta de escritura es un archivo o directorio concreto dentro del proyecto. Una lista vacía concede lectura. Cada cadena de `deps` debe ser un ID del mismo Run.

```json
{
  "title": "Revisar el brief",
  "role": "designer",
  "objective": "Identificar una hipótesis verificable en el brief.",
  "context": "Usar studio-project/brief.md del commit de partida.",
  "scope": "Primera hipótesis de diseño.",
  "writes": [],
  "deps": [],
  "deliverables": "Una hipótesis en el informe al director.",
  "constraints": "Lectura local y sin nuevos recursos.",
  "acceptance": "Incluye un resultado observable.",
  "verification": "El director coteja la hipótesis con el brief."
}
```

`task` crea la tarea y sus dependencias con Orca. Repetir el mismo contrato devuelve su ID. El límite predeterminado es de tres workers en ejecución, aparte del director. Cada lanzamiento usa el proveedor/modelo/esfuerzo efectivos, el repositorio de ese proyecto y la rama comprobada. El bloqueo local serializa las decisiones de lanzamiento. Dos trabajos independientes pueden ejecutarse a la vez, incluso con el mismo rol. Se comprueban propietarios de rutas, dependencias y reintentos antes de llamar a la API nativa. Los cambios locales de configuración se incorporan a la selección del director.

**Mensajes y revisión.** Envía preguntas a `dispatch:DISPATCH_ID` mediante `orca orchestration send --environment local --to dispatch:DISPATCH_ID --type question --subject "Consulta" --body "Pregunta concreta" --json`. El destinatario responde con `reply --id MESSAGE_ID`. Lee el resultado y las evidencias con `orca orchestration task-list --environment local --run RUN_ID --full --json`. Si se necesita una aprobación nativa, consulta `gate-create --help` y `gate-resolve --help` bajo `orca orchestration`. Sólo el propietario concede permisos fuera del encargo. [Protocolo de comunicación](../.studio/protocols/communication.md)

**Recuperación.** Abre el mismo checkout, inicia o reutiliza el director y ejecuta `resume`. La CLI contrasta el workspace, consulta Orca, vincula de nuevo el coordinador con `run-use` y muestra tareas, workers y worktrees de Git. Revisa las ramas con cambios pendientes, los commits reales y el estado de proyecto antes de continuar. Tras una respuesta perdida de creación, coteja el objetivo y su marca local con `orca orchestration run-list --environment local --json`; usa `resume --adopt RUN_ID` sólo para ese objetivo. Para una tarea o lanzamiento cuya respuesta se perdió, inspecciona `status`, el buzón y `worker-show`. Recupera la misma petición con los identificadores y las instrucciones que emitió Orca. Evita un segundo lanzamiento mientras la actividad del primero siga sin confirmar.

**Cierre.** Comprueba el diff y la verificación de cada worker, y ejecuta `release DISPATCH_ID`. Si la liberación es asíncrona, consulta `status` hasta ver `released`. `finish studio-project/status.md` comprueba que no hay tareas abiertas ni terminales retenidos, y que el registro de entrega está confirmado en Git. Guarda la ficha de recuperación como historial local. El Run permanece consultable en Orca.

**Métricas.** `status` consulta número de intentos, edad de la tarea desde su creación, estado, host, terminal y resultado según Orca. `supervise` aplica el plazo al intento desde su despacho. Cuenta los fallos, bloqueos y tareas completadas de la ejecución real. Registra tokens sólo cuando el proveedor entregue una medida atribuible al trabajo.
