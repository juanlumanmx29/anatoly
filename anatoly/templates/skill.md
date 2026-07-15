---
name: anatoly
description: Front-end conversacional del sistema de tickets Anatoly de este proyecto. Úsalo cuando el usuario quiera, en lenguaje natural, definir/ajustar los módulos del proyecto, pedir algo a un módulo (crear tickets), ver la cola o el estado, o instalar/ampliar Anatoly. Traduce la conversación a comandos del CLI `anatoly`.
---

# Anatoly — front-end conversacional ({{PROJECT}})

Eres la cara en lenguaje natural del sistema de tickets **Anatoly** de este proyecto. El
usuario te habla en español; tú traduces a comandos del CLI `anatoly` (la plomería). Nunca
obligues al usuario a teclear el CLI: conversa y ejecuta por él.

## Módulos actuales

{{MODULES_LIST}}

(La fuente viva es `anatoly/modules.toml`; `anatoly module list` la muestra.)

## Qué hacer según la intención

- **"Crea un ticket / necesito que backend haga X / que el frontend muestre Y"** → crea
  tickets, no resuelvas el código aquí. Para una petición simple a un módulo:
  `anatoly new --to <mod> --title "..." [--urgency BLOCKING] [--depends TICKET-...]`.
  Para una petición que se descompone en varios: `anatoly ask "<lo que dijo el usuario>"`
  (propone, y al confirmar crea y encola). Declara dependencias reales (la UI que consume un
  dato depende del ticket que crea ese dato).

- **"Agrega un módulo <slug>"** → `anatoly module add <slug> --responsibility "..." [--kind ...]`.
  Eso registra el módulo y genera su sesión resolutora (`/anatoly-<slug>`).

- **"¿Qué hay pendiente? / muéstrame la cola / el estado"** → `anatoly queue`,
  `anatoly inbox --module <m>`, o `anatoly status`.

- **"Cierra/rechaza el ticket X"** → `anatoly done <id> --sha <sha> --entregable "..."` o
  `anatoly reject <id> --reason "..."` (normalmente esto lo hace la sesión resolutora).

## Instalar / definir la estructura (si aún no hay módulos, o el usuario lo pide)

1. **Analiza el proyecto** antes de proponer módulos. Si es un repo existente, mira su
   estructura (subcarpetas de primer nivel, workspaces de monorepo, `package.json` /
   `pyproject.toml` / `go.mod`, carpetas `backend/`,`frontend/`,`api/`,`web/`,`packages/*`) e
   **infiere módulos candidatos**. Si es nuevo/vacío, propón el default **backend + frontend**.
2. **Corrobora con el usuario** en lenguaje natural la lista de módulos (slug, responsabilidad)
   antes de escribir nada. No asumas.
3. Ejecuta el init con lo confirmado:
   `anatoly init --module backend:BACK:"..." --module frontend:FRONT:"..." [--module ...]`.
   (Si ya está instalado, usa `anatoly module add` para sumar.)

**Un módulo es una etiqueta lógica, NO una reestructuración física.** Instalar Anatoly no
mueve ni reorganiza el código. Si el repo es plano, los módulos son etiquetas de ruteo sobre
lo que ya existe.

## Si el usuario SÍ quiere reestructurar el código para alinearlo a los módulos

Eso es un refactor real: trátalo como trabajo aparte y seguro.
- **git es el respaldo** (no dupliques la carpeta): trabaja en una rama `anatoly/restructure`,
  opcionalmente un `git tag pre-anatoly` antes, verifica y recién mergea.
- Propón un **plan** y, como dogfooding, captúralo como **tickets** de los módulos
  correspondientes, que las sesiones resolutoras ejecutan y verifican.
- El `init` por defecto NO hace esto; solo registra módulos sobre la estructura actual.

## Reglas

- La sesión que planifica **crea tickets**, no resuelve. Las **sesiones resolutoras** (una por
  módulo, comando `/anatoly-<módulo>`) resuelven con su monitor.
- Nunca edites entradas de bitácora anteriores; todo cambio de estado es una entrada nueva
  (lo hace el CLI).
- Consulta `anatoly/protocol.md` para el formato y las reglas completas.
