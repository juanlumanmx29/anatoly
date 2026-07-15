# Anatoly

Sistema de tickets **personal**, instalable **por proyecto**. Un solo operador, una sola
máquina: sin servidor, sin base de datos, sin remoto ni sincronización. Los tickets viven
en una carpeta `anatoly/` dentro del proyecto (visible, commiteada con el repo), como
archivos markdown con **bitácora append-only**. La coordinación es una **cola local**
(`anatoly/queue.log`) que los **monitores** de las sesiones resolutoras vigilan.

Es la simplificación mono-usuario de un sistema de tickets multiusuario más completo: se
conserva la semántica probada de tickets (estado efectivo, dependencias, urgencias, ciclos,
triage) y se elimina toda la maquinaria distribuida (remoto, pull/push, `merge=union`,
identidad de máquina, choques).

La interfaz primaria es **lenguaje natural en Claude Code**: hablas con la skill `anatoly`
y ella traduce a comandos del CLI. El CLI es la plomería determinista (estado, git, IDs).

## Instalar

Requiere Python 3.11 o superior.

```bash
pipx install .        # o: pip install -e .
```

## Instalar en un proyecto

Conversando en Claude Code ("instala anatoly, va a tener backend y frontend"), o directo:

```bash
cd /ruta/a/mi-proyecto
anatoly init                                   # propone backend + frontend
anatoly init --module backend:BACK:"API y dominio" --module frontend:FRONT:"UI"
```

`init` crea la carpeta viva `anatoly/` (tickets, cola, `modules.toml`, protocolo, prompts de
sesión), instala la skill `anatoly` y un comando `/anatoly-<módulo>` por módulo en `.claude/`,
escribe un bloque gestionado en el `CLAUDE.md` del proyecto, e inicia/usa git (auto-commit
acotado por pathspec a `anatoly/`). En un proyecto existente, la skill analiza el repo y
**propone** los módulos para que los corrobores; nunca reestructura el código.

## Uso diario

```bash
# Planificar (crear tickets):
anatoly ask "que haya un botón que pida el RUT y lo valide"
anatoly new --to backend --title "Endpoint valida RUT" --urgency BLOCKING

# Ver:
anatoly queue                       # cola global priorizada
anatoly inbox --module backend      # cola de un módulo
anatoly status                      # panorama (deadlocks, stale)

# Resolver (una sesión por módulo, con monitor):
anatoly watch --module backend      # bloquea hasta que haya trabajo del módulo
anatoly take TICKET-BACK-1
#   … resuelves en el código del módulo, commiteas …
anatoly done TICKET-BACK-1 --sha <sha> --entregable "POST /rut/validar → {valido: bool}"
```

## Dos roles

- **Planificar** — cualquier sesión que necesita algo de un módulo **crea un ticket** (no lo
  resuelve): `anatoly ask` / `anatoly new`, o simplemente hablándole a la skill.
- **Resolver** — una sesión separada por módulo corre `/anatoly-<módulo>`: su **monitor**
  vigila `anatoly/queue.log`, y al aparecer trabajo de su módulo lo resuelve y cierra.

## Cómo funciona (sin fricción de git)

- **Un archivo por ticket** (`anatoly/tickets/TICKET-<PREFIJO>-NN.md`), bitácora append-only:
  el estado se deriva de la última entrada; nunca se edita una anterior.
- **La cola no se versiona como verdad**: se calcula al vuelo (`queue.py`); `queue.log` es el
  disparador que el monitor observa.
- **Auto-commit acotado**: Anatoly commitea solo rutas `anatoly/` (pathspec), sin tocar tus
  cambios de código sin commitear.
- **Un módulo es una etiqueta lógica de ruteo**, no una reestructuración física del proyecto.

## Estructura del paquete

- `anatoly/` — el CLI: `model`, `queue`, `cycles` (lógica de tickets/cola/deadlock),
  `registry`, `coordinator` (planner NL→tickets), `gitlocal` (git local-only), `config`
  (por proyecto), `claudemd` (bloque en CLAUDE.md), `watch` (el monitor), `cli`.
- `anatoly/templates/` — la skill conversacional, el protocolo, los prompts de sesión
  (planner/resolutor) y el comando por módulo que instala `init`.
- `tests/` — unitarios (`pytest`) + `e2e.sh` (git real: init nuevo/existente, ask con fake
  claude, monitor, take/done con desbloqueo de dependencia, deadlock, pathspec).

## Pruebas

```bash
python3 -m pytest tests/       # unitarios (33)
bash tests/e2e.sh              # end-to-end con git real (29 checks)
```

## Licencia

MIT — ver [LICENSE](LICENSE).
