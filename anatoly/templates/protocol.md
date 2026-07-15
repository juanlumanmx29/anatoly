# Protocolo de tickets de Anatoly — {{PROJECT}}

Sistema de tickets **personal** (un solo operador). El estado vive en esta carpeta
`anatoly/`, commiteada con el proyecto. Cada ticket es **un archivo** append-only. El CLI
`anatoly` hace la plomería; normalmente lo invocas conversando con la skill `anatoly` en
Claude Code.

## Formato de un ticket

Archivo `anatoly/tickets/TICKET-<PREFIJO>-NN.md`:

```markdown
# TICKET-BACK-3 — Endpoint que valida el RUT

- **Para**: backend
- **Abierto**: 2026-07-15 por plan
- **Urgencia**: BLOCKING | NORMAL
- **Depende-de**: TICKET-FRONT-1        (opcional)
- **Caduca**: 2026-08-01                (opcional)

**Motivación**: por qué se pide.
**Cambio solicitado**: el cambio concreto, pasos/código si aplica.
**Criterio de aceptación**: cómo sabes que quedó listo.
**Verificación independiente**: cómo verifica quien resuelve, sin acceso al origen.

## Bitácora

### OPEN — 2026-07-15 — plan — a1b2c3d4
Ticket creado.
```

## Reglas

1. **Append-only.** El estado se deriva de la **última entrada** de la bitácora. Para
   cambiar de estado se **añade una entrada al final**; nunca se edita una anterior.
2. **Un archivo por ticket.** IDs `TICKET-<PREFIJO>-NN`; el prefijo identifica el módulo
   origen, `NN` es un contador por prefijo. `anatoly` los aloca.
3. **Dependencias explícitas** con `Depende-de:`. El ticket no es tomable hasta que sus
   dependencias cierren. Ciclos = DEADLOCK (los reporta `anatoly status`).
4. **La cola** (`anatoly/queue.log`) es append-only: cada creación/toma/cierre agrega una
   línea. Es lo que los **monitores** de las sesiones resolutoras vigilan.
5. **IN-PROGRESS antes de tocar código** (`anatoly take`). Con un solo usuario no hay
   candados; es una señal para no duplicar trabajo entre sesiones paralelas.
6. **Cierre con `anatoly done <id> --sha <sha> --entregable "<qué queda disponible>"`.** El
   sha apunta al commit de código; el Entregable es lo que el consumidor necesita.

## Dos roles

- **Planificar**: cualquier sesión que necesita algo de un módulo **crea un ticket** (no lo
  resuelve ahí). En lenguaje natural con la skill `anatoly`, o `anatoly new` / `anatoly ask`.
- **Resolver**: una sesión por módulo corre su comando `/anatoly-<módulo>`; su monitor espera
  trabajo en la cola y lo resuelve.

## Estados

`OPEN` · `IN-PROGRESS` · `DONE` · `REJECTED` · `REOPENED`/`UPDATE`/`UNBLOCKED` (equivalen a
OPEN) · `NOTE` (informativo) · `DRAFT` (no entra a la cola).
