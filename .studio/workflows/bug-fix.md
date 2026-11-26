# Corrección de errores

**Entrada**. [Informe](../templates/bug-report.md) con versión, entorno y diferencia entre el resultado esperado y el observado.

1. Reproduce con el caso mínimo y conserva logs o captura. Si es intermitente, registra frecuencia, semillas, condiciones y evidencia disponible.
2. Localiza la causa, aplica el cambio y repite el caso en condiciones equivalentes. Añade una regresión automatizada cuando capture un fallo que la suite actual no cubre.
3. Comprueba recorridos contiguos y el build afectado cuando el problema dependa del empaquetado o el dispositivo.

**Salida**. Revisión, estado de reproducción antes y después y resultado de las comprobaciones. Si falta evidencia, el incidente conserva responsable y estado abierto.

**Handoff**. A QA o al dueño de la entrega, con severidad, pasos, build y deuda conocida.

**Jam**. Prioriza arranque, bloqueos del bucle, pérdida de progreso y fallos que impidan entregar.
