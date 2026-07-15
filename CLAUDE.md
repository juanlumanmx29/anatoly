# Anatoly — instrucciones para Claude

Estas son las instrucciones para una sesión de Claude Code que abre **este** repositorio
para trabajar en el código de Anatoly. También resumen, al final, cómo se usa Anatoly
dentro de otro proyecto.

## Qué es Anatoly

Anatoly es un **sistema de tickets personal, instalable por proyecto**: un solo operador,
una sola máquina, sin servidor, sin base de datos, sin remoto ni sincronización. Los
tickets viven en una carpeta `anatoly/` dentro del proyecto (visible, commiteada con el
repo) como archivos markdown con **bitácora append-only**; la coordinación es una **cola
local** (`anatoly/queue.log`) que los monitores de las sesiones resolutoras vigilan. Está
escrito en Python usando **solo la librería estándar** y su interfaz primaria es lenguaje
natural en Claude Code: el CLI `anatoly` es la plomería determinista (estado, git, IDs).

## Arquitectura del paquete (`anatoly/`)

- **`model.py`** — Modelo de ticket: formato de archivo, parseo, IDs y **estado efectivo**.
  Cada ticket es UN archivo `TICKET-<PREFIJO>-NN.md` con una cabecera-spec (escrita una vez)
  y una bitácora append-only; el estado vigente se deriva de la **última entrada**. Define
  `Entry`, `Ticket`, el parseo por regex, la alocación de números por prefijo y el render de
  tickets/entradas nuevas. El "autor" de una entrada es la sesión/módulo que actúa (`plan`,
  `backend`), no una persona.
- **`queue.py`** — Cola priorizada. A partir de los tickets parseados produce las secciones
  BLOCKING / NORMAL / bloqueados por dependencia / en progreso, más stale, banners de triage
  (WIP soft de OPEN por módulo), cerrados recientes y detección de huérfano (IN-PROGRESS sin
  movimiento). `compute()`, `filter_by_module()` y `render_text()` para el CLI. `workable()`
  es el conjunto tomable (BLOCKING antes que NORMAL).
- **`cycles.py`** — Detección de ciclos de dependencia (DEADLOCK) por DFS sobre el grafo
  dirigido `{nodo: set(deps)}`, con deduplicación por rotación canónica. Una sola función:
  `find_cycles()`.
- **`registry.py`** — Registro de módulos: lee `anatoly/modules.toml`. Cada módulo declara
  `prefix`, `responsibility` (que el planner usa para enrutar), `kind` y un `path` opcional.
  Un módulo es una **etiqueta lógica de ruteo**, no una reestructuración física del código.
  Expone `Registry`, `Module`, `default_prefix()` y `render_module_block()`.
- **`coordinator.py`** — Planner: convierte lenguaje natural en tickets enrutados. Arma el
  prompt de descomposición (petición + módulos + formato) y lo pasa por Claude headless
  (`claude -p`); parsea el arreglo JSON resultante. Las dependencias intra-lote se expresan
  por índice 0-based o por ID existente. `build_prompt()`, `run_claude()`, `parse_response()`,
  `decompose()`.
- **`gitlocal.py`** — Capa git **local-only**: auto-commit **acotado por pathspec**, sin
  remoto ni reintentos. Solo commitea las rutas que Anatoly toca para no arrastrar los
  cambios de código sin commitear del usuario; inicializa el repo si hace falta. Todo error
  de git es **no fatal**: el ticket ya quedó en disco, el commit es comodidad. `GitRepo` con
  `commit_paths()` y `autocommit()`.
- **`config.py`** — Configuración y rutas **por proyecto** (no por máquina). `find_root()`
  sube desde el cwd buscando `anatoly/modules.toml`, de modo que los comandos funcionan desde
  cualquier subdirectorio. Define el dataclass `Config` (origen por defecto, `claude_cmd`,
  `poll_seconds`, `notify`, `git_autocommit`) y los helpers de rutas.
- **`claudemd.py`** — Mantiene un **bloque gestionado** en el `CLAUDE.md` del proyecto usuario
  (upsert entre marcadores `<!-- anatoly:start -->` / `<!-- anatoly:end -->`), para no pisar
  el resto del archivo. Documenta módulos y cómo operar. `upsert_block()`, `build_block()`,
  `write_project_block()`, `refresh()`.
- **`watch.py`** — El **monitor**: vigila la cola y dispara cuando hay trabajo tomable para un
  módulo. Poll de bajo costo (usa `fswatch` si existe); `queue.log` es el disparador barato.
  Modos `--once` y `--timeout` para no colgar scripts. `append_event()` es la línea que se
  appendea a la cola en cada creación/toma/cierre.
- **`cli.py`** — El CLI `anatoly` (argparse): la plomería que la skill invoca. Comandos:
  `init`, `module add/list`, `ask`, `new`, `queue`, `inbox`, `watch`, `take`, `done`,
  `reject`, `show`, `status`.

### Plantillas (`anatoly/templates/`)

Se instalan/rellenan en el proyecto usuario durante `init` (placeholders `{{PROJECT}}`,
`{{MODULE}}`, `{{PREFIX}}`, etc.):

- **`skill.md`** — La skill conversacional `anatoly`: front-end en lenguaje natural que
  traduce la conversación a comandos del CLI (crear tickets, ver la cola, instalar/ampliar
  módulos, analizar el repo y **proponer** módulos sin reestructurar código).
- **`protocol.md`** — El protocolo: formato del ticket, reglas append-only, estados,
  dependencias/DEADLOCK y los dos roles. Es la referencia de verdad que consultan las sesiones.
- **`planner.md`** — Prompt fuente de la sesión planificadora: escuchar la intención,
  descomponer y enrutar a los módulos correctos, declarar dependencias reales, crear tickets
  auto-contenidos.
- **`resolve.md`** — Prompt fuente de una sesión resolutora por módulo: el ciclo
  monitor → tomar → resolver en el código → cerrar con `done --sha --entregable`.
- **`command.md`** — El comando `/anatoly-<módulo>` que instala `init`: versión compacta del
  bucle resolutor, invocable como slash-command (opcionalmente envuelto en `/loop`).

(También hay `modules_header.toml` y `readme.md`, que siembran `anatoly/modules.toml` y el
README de la carpeta viva.)

## Convenciones al contribuir

- **Solo stdlib de Python, cero dependencias.** El paquete no debe importar nada fuera de la
  librería estándar (`requires-python >= 3.11`; se usa `tomllib`, `argparse`, `subprocess`,
  `re`, `secrets`, `dataclasses`, `pathlib`, etc.). No agregues dependencias de runtime ni de
  test más allá de `pytest` para el desarrollo.
- **Bitácora append-only.** Nunca edites una entrada previa de la bitácora ni reescribas el
  estado en su lugar: todo cambio de estado es una **entrada nueva al final**; el estado
  efectivo se deriva de la última entrada. El código y las pruebas dependen de esta semántica.
- **Commits del CLI acotados por pathspec.** Los auto-commits deben tocar **solo rutas de
  Anatoly** (`anatoly/`, `.claude/`, `CLAUDE.md`) vía pathspec explícito, nunca `git add -A`.
  No arrastres los cambios de código sin commitear del usuario; el e2e verifica que ningún
  commit toque nada fuera de esas rutas.
- **Idioma.** Comentarios, docstrings y documentación en **español neutro / latinoamericano**.
  Evita rioplatense (nada de "vos/tenés/agarrá/che"); prefiere "tú" o formas impersonales,
  "tienes", "toma". Mantén la consistencia con los archivos existentes.
- **Tono profesional y directo, sin emojis** en el código y la documentación (los pocos
  símbolos como `▶`/`⚠` que ya usa el render de la cola son parte de la UI existente).

## Cómo correr las pruebas

```bash
python3 -m pytest tests/     # unitarios (model, queue, cycles, registry, coordinator, cli)
bash tests/e2e.sh            # end-to-end con git real
```

El e2e ejercita init (proyecto nuevo y existente que preserva su `CLAUDE.md`), creación de
tickets (manual + `ask` con un fake claude), la cola, el monitor, `take`/`done` con
desbloqueo de dependencia, DEADLOCK y que los commits queden acotados por pathspec.

Variables de entorno de prueba:

- **`ANATOLY_FAKE_CLAUDE`** — Ruta a un ejecutable que recibe el prompt por stdin y emite el
  JSON de tickets; permite probar `ask` sin autenticación ni llamada real a Claude.
- **`ANATOLY_ROOT`** — Fuerza la raíz del proyecto Anatoly (evita el ascenso desde el cwd);
  útil para correr comandos contra un proyecto temporal en las pruebas.

## Cómo se usa Anatoly en un proyecto (resumen)

1. **Instalar en el proyecto**: `anatoly init` (propone `backend` + `frontend`; acepta
   `--module slug:PREFIJO:"responsabilidad"`, `--interactive` o `--no-modules`). Crea la
   carpeta viva `anatoly/`, instala la skill y un comando `/anatoly-<módulo>` por módulo,
   escribe el bloque gestionado en el `CLAUDE.md` del proyecto e inicia/usa git con auto-commit
   acotado. En un repo existente, la skill analiza la estructura y **propone** módulos para
   corroborar; nunca reestructura el código.
2. **Modelo de dos roles**:
   - **Planificar** — cualquier sesión que necesita algo de un módulo **crea un ticket** (no lo
     resuelve): `anatoly ask "<intención>"` / `anatoly new --to <mod> --title "..."`, o
     hablándole a la skill.
   - **Resolver** — una sesión separada **por módulo** corre `/anatoly-<módulo>`; su monitor
     `anatoly watch --module <X>` bloquea hasta que aparece trabajo tomable de ese módulo, y al
     dispararse lo toma (`take`), lo resuelve en el código y lo cierra
     (`done --sha <sha> --entregable "..."`).
3. **Un módulo es una etiqueta lógica de ruteo**, no una reestructuración física del proyecto.
   Instalar Anatoly no mueve ni reorganiza carpetas; los módulos son etiquetas sobre lo que ya
   existe (con un `path` opcional que apunta a dónde vive ese código hoy).

## Principio de diseño (no reintroducir)

Anatoly es deliberadamente **mono-usuario y local**. No reintroduzcas la capa distribuida de
la que prescinde a propósito: nada de remoto, pull/push ni sincronización, `merge=union`,
identidad de máquina, detección de "choques" entre personas ni la maquinaria de reintentos.
El estado en disco es la fuente de verdad; git local es respaldo/undo. La única concurrencia
contemplada son sesiones paralelas del mismo operador, y para eso basta la señal blanda de
IN-PROGRESS y el aviso de huérfano.
