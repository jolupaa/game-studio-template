# Comunicación

El propietario recibe decisiones y entregas del director. Dos especialistas pueden resolver directamente una dependencia concreta. Un cambio de alcance, arquitectura compartida, identidad creativa o fecha requiere registro en la memoria del proyecto y aviso al director.

| Tipo del estudio | Mecanismo de Orca |
|---|---|
| TASK_ASSIGNMENT | `task-create` y `worker-start` con el spec registrado |
| QUESTION, ANSWER | `ask` o `send --type question` y `reply --id` |
| HANDOFF | `send --type handoff` con commit y pasos de integración |
| BLOCKER, ESCALATION | `send --type escalation` desde el worker con el impedimento y acción solicitada |
| DESIGN_PROPOSAL, TECHNICAL_DECISION, BUG_REPORT | `send --type status`, tipo del estudio en el asunto |
| REVIEW_REQUEST, REVIEW_RESULT | Encargo dependiente a QA y evidencia en su entrega |
| TASK_COMPLETED | `send --type worker_done --outcome succeeded` o `failed` desde el Dispatch real |

Usa el destinatario real que figure en el recibo. El encabezado nativo identifica remitente, receptor y hora. En el cuerpo indica proyecto, ID de tarea, prioridad, tipo, hallazgo o decisión, referencias relativas, evidencia y acción esperada cuando correspondan. Para texto multilínea usa `--body-file`. El worker copia los identificadores y el comando de cierre de su propio preámbulo Orca. Un recibo de envío acredita entrega al buzón. La respuesta o el entregable acredita que se atendió.

Una pregunta concreta admite una respuesta breve. Tras dos intercambios sin decisión, envía un bloqueo con alternativas. Persiste el acuerdo y la evidencia en el proyecto; conserva la conversación en el buzón nativo.
