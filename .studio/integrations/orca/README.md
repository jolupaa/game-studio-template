# Orca local

Versión ensayada: 1.4.277. `orca status --environment local --json` debe devolver `ok` y `runtime.reachable`. La disponibilidad del proveedor se comprueba con `orca agent installed --environment local --json`. El director conserva los recibos y utiliza exclusivamente identificadores emitidos por Orca.

El archivo nativo `orca.yaml` usa `scripts.setup`, `setupAgentStartupPolicy: wait-for-setup` y una pestaña de terminal titulada Estudio. El setup valida el checkout con Python y termina. Un director sólo se inicia por acción explícita. El shell del hook debe resolver `python` a Python 3.10 o posterior. Se puede adaptar a `python3` en el proyecto. No se comparten directorios locales entre worktrees. Las reglas de equipo residen en la configuración propia del estudio.

`python .studio/scripts/studio.py setup` comprueba la configuración y prepara las skills oficiales del proveedor configurado. La CLI no mantiene un servicio de planificación en segundo plano. Para revisar el contrato exacto de la versión instalada usa `orca skills get orchestration --full`, `orca skills get orca-cli --full` y la ayuda del subcomando. La interfaz de roles sigue siendo portable entre máquinas que verifiquen esas operaciones. Las preferencias de la aplicación determinan la superficie de chat o terminal. Los roles y límites pertenecen a la plantilla.

[Documentación de Orca](https://orca.dev/docs) · [Orquestación](https://orca.dev/docs/cli/orchestration) · [Código oficial](https://github.com/stablyai/orca)
