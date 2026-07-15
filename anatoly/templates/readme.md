# anatoly/ — sistema de tickets de {{PROJECT}}

Carpeta viva del sistema de tickets **Anatoly** (personal, un solo operador). Se opera en
lenguaje natural desde Claude Code (skill `anatoly`); el CLI `anatoly` es la plomería.

## Contenido

- `tickets/` — un archivo `TICKET-<PREFIJO>-NN.md` por ticket (bitácora append-only).
- `queue.log` — cola append-only de eventos; lo que vigilan los monitores de las resolutoras.
- `modules.toml` — registro vivo de módulos (destinos de ticket / sesiones resolutoras).
- `config.toml` — configuración por proyecto.
- `protocol.md` — formato y reglas de los tickets.
- `sessions/` — prompts fuente: `planner.md` y uno por módulo resolutor.

En `.claude/` se instalan: la skill `anatoly` (front-end conversacional) y un comando
`/anatoly-<módulo>` por cada módulo (sesión resolutora con monitor).

## Uso diario (por lenguaje natural, o CLI directo)

```bash
# Planificar (crear tickets):
anatoly ask "que haya un botón que pida el RUT y lo valide"
anatoly new --to backend --title "Endpoint valida RUT" --urgency BLOCKING

# Ver:
anatoly queue
anatoly inbox --module backend
anatoly status

# Resolver (sesión del módulo):
anatoly watch --module backend      # el monitor
anatoly take TICKET-BACK-1
#   … resuelves en el código, commiteas …
anatoly done TICKET-BACK-1 --sha <sha> --entregable "POST /rut/validar → {valido: bool}"
```

## Notas

- Sin servidor, sin base de datos, sin remoto: todo local, commiteado con el proyecto.
- Un módulo es una etiqueta lógica de ruteo, no una reestructuración física del código.
