#!/usr/bin/env bash
# End-to-end de Anatoly con git real. Ejercita init (proyecto nuevo y existente), creación
# de tickets (manual + ask con fake claude), la cola, el monitor, take/done con desbloqueo
# de dependencia, deadlock, y que los commits estén acotados por pathspec a anatoly/.
set -u

ROOT_PKG="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONPATH="$ROOT_PKG"
ANA() { python3 -m anatoly.cli "$@"; }

PASS=0; FAIL=0
check() {  # check "descripción" <cond-exit-code>
  if [ "$2" -eq 0 ]; then PASS=$((PASS+1)); echo "  ok  - $1";
  else FAIL=$((FAIL+1)); echo "  FAIL- $1"; fi
}
has() { grep -q -- "$2" "$1"; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
PROJ="$WORK/miapp"
mkdir -p "$PROJ"

echo "== init (proyecto nuevo, default backend+frontend) =="
ANA init --project "$PROJ" --name MiApp >/dev/null 2>&1; check "init corre" $?
[ -f "$PROJ/anatoly/modules.toml" ]; check "anatoly/modules.toml existe" $?
[ -f "$PROJ/anatoly/queue.log" ]; check "anatoly/queue.log existe" $?
[ -f "$PROJ/.claude/skills/anatoly/SKILL.md" ]; check "skill anatoly instalada" $?
[ -f "$PROJ/.claude/commands/anatoly-backend.md" ] && [ -f "$PROJ/.claude/commands/anatoly-frontend.md" ]; check "comandos resolutores por módulo" $?
[ -f "$PROJ/CLAUDE.md" ] && has "$PROJ/CLAUDE.md" "anatoly:start"; check "bloque gestionado en CLAUDE.md" $?

echo "== git: primer commit acotado a anatoly/.claude/CLAUDE.md =="
git -C "$PROJ" rev-parse HEAD >/dev/null 2>&1; check "hay commit inicial" $?
OUTSIDE=$(git -C "$PROJ" ls-files | grep -vE '^(anatoly/|\.claude/|CLAUDE\.md$)' | wc -l | tr -d ' ')
[ "$OUTSIDE" = "0" ]; check "no se trackeó nada fuera de anatoly/.claude/CLAUDE.md" $?

export ANATOLY_ROOT="$PROJ"

echo "== fake claude + ask =="
FAKE="$WORK/fake_claude.py"
cat > "$FAKE" <<'PY'
#!/usr/bin/env python3
import sys, json
sys.stdin.read()
print(json.dumps([
  {"dest":"backend","title":"Guardar RUT","urgency":"NORMAL"},
  {"dest":"frontend","title":"Boton RUT","urgency":"NORMAL","depends_on":[0]},
]))
PY
chmod +x "$FAKE"
ANATOLY_FAKE_CLAUDE="$FAKE" ANA ask "guardar y pedir el RUT" --auto >/dev/null 2>&1; check "ask crea tickets" $?
has "$PROJ/anatoly/queue.log" "OPEN backend TICKET-BACK-1"; check "queue.log appendeado (backend)" $?
has "$PROJ/anatoly/queue.log" "OPEN frontend TICKET-FRONT-1"; check "queue.log appendeado (frontend)" $?

echo "== new manual (BLOCKING) =="
ANA new --to backend --title "Endpoint valida RUT" --urgency BLOCKING >/dev/null 2>&1; check "new manual corre" $?
[ -f "$PROJ/anatoly/tickets/TICKET-BACK-2.md" ]; check "id incremental por prefijo (BACK-2)" $?

echo "== commits sólo tocan anatoly/ =="
CHANGED_OUT=$(git -C "$PROJ" log --name-only --pretty=format: | grep -vE '^$' | grep -vE '^(anatoly/|\.claude/|CLAUDE\.md$)' | sort -u | wc -l | tr -d ' ')
[ "$CHANGED_OUT" = "0" ]; check "ningún commit tocó código fuera de anatoly/.claude" $?

echo "== monitor =="
ANA watch --module backend --once >/dev/null 2>&1; check "watch backend dispara (hay trabajo)" $?
ANA watch --module frontend --once >/dev/null 2>&1; RC=$?; [ "$RC" -eq 1 ]; check "watch frontend NO dispara (bloqueado por dependencia)" $?

echo "== take + done desbloquea la dependencia =="
ANA take TICKET-BACK-1 --as backend >/dev/null 2>&1; check "take BACK-1" $?
ANA done TICKET-BACK-1 --sha abc1234 --entregable "campo rut" --as backend >/dev/null 2>&1; check "done BACK-1" $?
ANA watch --module frontend --once >/dev/null 2>&1; check "watch frontend ahora SÍ dispara" $?
ANA show TICKET-BACK-1 2>/dev/null | grep -q "DONE"; check "bitácora append-only con DONE" $?

echo "== reject =="
ANA new --to backend --title "obsoleto" >/dev/null 2>&1
ANA reject TICKET-BACK-3 --reason "no aplica" >/dev/null 2>&1; check "reject corre" $?
ANA show TICKET-BACK-3 2>/dev/null | grep -q "REJECTED"; check "ticket rechazado" $?

echo "== deadlock (ciclo de dependencia) =="
ANA new --to backend --title "A" --depends TICKET-FRONT-2 >/dev/null 2>&1   # BACK-4
ANA new --to frontend --title "B" --depends TICKET-BACK-4 >/dev/null 2>&1   # FRONT-2
ANA status 2>/dev/null | grep -q "DEADLOCK"; check "status reporta DEADLOCK" $?

echo "== module add scaffolda =="
ANA module add infra --responsibility "CI y despliegue" >/dev/null 2>&1; check "module add corre" $?
[ -f "$PROJ/.claude/commands/anatoly-infra.md" ] && [ -f "$PROJ/anatoly/sessions/infra.md" ]; check "scaffolding de infra" $?
has "$PROJ/CLAUDE.md" "infra"; check "CLAUDE.md refrescado con infra" $?

echo "== init en proyecto EXISTENTE preserva CLAUDE.md =="
PROJ2="$WORK/existente"
mkdir -p "$PROJ2/backend" "$PROJ2/frontend"
printf '# Existente\n\nNo perder.\n' > "$PROJ2/CLAUDE.md"
( cd "$PROJ2" && git init -q -b main && git add -A && git commit -qm base )
ANATOLY_ROOT="" ANA init --project "$PROJ2" --module backend:BACK:"API" --module frontend:FRONT:"UI" >/dev/null 2>&1; check "init en existente corre" $?
has "$PROJ2/CLAUDE.md" "No perder."; check "contenido previo de CLAUDE.md preservado" $?
has "$PROJ2/CLAUDE.md" "anatoly:start"; check "bloque Anatoly agregado sin pisar" $?

echo
echo "== RESUMEN: $PASS ok, $FAIL fail =="
[ "$FAIL" -eq 0 ]
