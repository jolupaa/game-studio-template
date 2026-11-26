# Trabajo diario

Abre la raíz del videojuego en Orca. Si acabas de crear el repositorio, sigue primero la [instalación](INSTALLATION.md). Después ejecuta:

```sh
python .studio/scripts/studio.py doctor
python .studio/scripts/studio.py validate --online
python .studio/scripts/studio.py start
```

Describe el juego al director. Por ejemplo, indica la experiencia que buscas, para quién, plataformas y límites del primer hito. El director consulta el brief y detecta las decisiones que requieren tu criterio. En un juego existente revisa la rama actual, el motor, los assets y las pruebas antes de proponer un cambio. Si ya tienes un chat de dirección, reutilízalo. `start --prompt-only` devuelve instrucciones para una sesión abierta.

| Acción del propietario | Trabajo del director |
|---|---|
| Acordar una visión y un alcance inicial | Conservar el brief, las hipótesis y las opciones de validación |
| Pedir un prototipo | Seleccionar el workflow y probar pronto la mecánica con recursos provisionales |
| Aprobar el vertical slice | Planificar entregas con dependencias, builds y revisión separada |
| Revisar una entrega | Presentar commit, evidencia reproducible, riesgos y costes pendientes |
| Volver tras un reinicio | Ejecutar `resume`, leer estado y contrastar los worktrees con Orca |

Los [workflows](../.studio/workflows/) y [formatos](../.studio/templates/) se aplican por necesidad. Conserva en `studio-project/` un estado breve, referencias a builds, decisiones y defectos abiertos. Amplía GDD, arquitectura, Art Bible, backlog e historial cuando el proyecto los necesite. En un prototipo corto basta con hipótesis, build y observaciones.

Los prototipos conjuntos de diseño y programación con modelos provisionales toman como referencia la práctica descrita por Team Asobi. La incorporación de observaciones de jugadores a la priorización sigue la experiencia documentada por Supergiant durante Hades. [Entrevista oficial con Team Asobi](https://blog.playstation.com/2024/09/09/astro-bot-how-team-asobi-created-a-unified-vision-for-fun/) · [Supergiant sobre Hades](https://www.supergiantgames.com/blog/hades-now-out-of-early-access/)
